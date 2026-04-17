import os
import sys
import datetime
import setproctitle
import shutil, time
import asyncio
import ast
from typing import Dict, Optional, Any, List, Callable, Coroutine
from utils.scenario_basic import ScenarioBasic
from utils.scenario_watchdog import ScenarioWatchdog
from middleware.socket_server import SocketServer
from middleware.rest_api_server import RestApiServer
from middleware.parse_gateway import ParseGateway 
from middleware.mongodb_gateway import MongoDBGateway
from importlib import import_module
from threading import Thread, get_ident, Lock
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from utils.socket_communication import get_ip_address

logger = setup_logger(__name__)

class ScenarioApp(ScenarioBasic, Thread):
    """Main application class for managing scenario execution and system components"""

    instances: list = []

    def __init__(self, description: Optional[str] = None, _id: Optional[str] = "scenario_app", 
                 settings: Optional[Dict] = {}, system: Optional[Any] = None,
                 app_name: str = "scenario-v6"):
        """Initialize the ScenarioApp
        
        Args:
            description: Optional description of the app
            _id: Optional unique identifier
            settings: Optional dictionary of settings
            system: Optional system object
            app_name: Name of the application (default: scenario-v6)
        """
        try:
            # Set process title
            setproctitle.setproctitle(app_name)

            # Initialize Thread first
            Thread.__init__(self)
            
            self._obj_container = {
                "script": {},
                "act": {},
                "assistant": {},
                "analyzer": {},
                "application": {},
                "element": {},
                "component": {},
                "interface": {},
                "middleware": {}
            }
            
            self._settings = settings
            self.instances.append(self)
            self._system = system

            self._event_loop = None
            self._event_loop_thread_id = None  # Store the thread ID where event loop runs
            
            # Initialize background task management
            self._background_tasks: set = set()  # Track background tasks to prevent garbage collection
            
            # Lazy-initialized secondary event loop for blocking calls from main loop thread
            self._secondary_event_loop = None
            self._secondary_loop_thread = None 
            
            # Initialize ScenarioBasic
            ScenarioBasic.__init__(self, type="scenario_app", sub_type="scenario_app", _id=_id, description=description, app=self)
            
            # Initialize servers and databases
            self._socket_server = None
            self._rest_api_server = None
            self._live_db = None
            self._db = None
            
            self._watchdog = ScenarioWatchdog(app=self)

            # Initialize with defaults - will be updated after server starts
            default_port = settings.get("socket_server_port", 5555)
            default_ip = settings.get("socket_server_ip", "0.0.0.0")
            self.dns_server = settings.get("socket_server_dns", "8.8.8.8")
            self.ip = None
            self.port = None
            
            # Set endpoint based on configuration
            if default_ip == "0.0.0.0" and settings.get("socket_server_dns") is not None:
                # Use get_ip_address to resolve external IP when binding to all interfaces
                resolved_ip = get_ip_address(dns_server=settings.get('socket_server_dns', '8.8.8.8'))
                self.endpoint = f"{resolved_ip}:{default_port}"
                self.ip = resolved_ip
                self.port = default_port
            else:
                # Use the configured IP directly
                self.endpoint = f"{default_ip}:{default_port}"
                self.ip = default_ip
                self.port = default_port

            # Set instance attributes
            self._alert_register: Dict = {}
            self._selected_script = None
            self._failed_inits: Dict = {}
            self.logo = "/static/pics/default_element.png"
            self._lock = Lock()
            self.active = True
            self._added_paths = []  # Track paths added via add_path

            # Initialize system if provided
            if self._system is not None:
                self._system.app = self
                # Create task for async update
                if hasattr(self._system, 'update'):
                    self._create_task(self._system.update(), return_result=False)

            #self.update()
        except Exception as e:
            logger.error(f"Failed to initialize ScenarioApp: {str(e)}")

    async def start(self) -> None:
        """Start the application"""
        
        self._event_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._event_loop)
        # Store the thread ID where the event loop is running
        self._event_loop_thread_id = get_ident()
        
        # Initialize task management for concurrent operations
        self._background_tasks: set = set()  # Track background tasks to prevent garbage collection
        
        logger.info(f"Event loop running in thread ID: {self._event_loop_thread_id}")

        time.sleep(0.5)
        
        # Initialize SocketServer
        self._socket_server = SocketServer(
            _id="socket_server",
            description="Socket Server Middleware for scenario app",
            app=self,
            host=self._settings.get("socket_server_ip", "0.0.0.0"),
            port=self._settings.get("socket_server_port", 5555)
        )
        self._socket_server.start()
        
        logger.info("SocketServer event loop is ready")
        
        # Create tasks for concurrent initialization
        startup_tasks = []
        
        # Create default socket interface task
        async def create_socket_interface():
            try:
                # Use ScenarioApp's _create_task method for elegant cross-thread execution
                result = await self._socket_server.create_socket_interface(
                        interface_name="default",
                        message_format="json"
                    )
                
                logger.info("Default socket interface created successfully")
                
            except Exception as e:
                logger.error(f"Failed to create default socket interface: {str(e)}")
        
        startup_tasks.append(create_socket_interface())
        
        # Initialize LiveDBGateway if settings are available
        if self._live_db is None:
            async def initialize_parse_gateway():
                try:
                    parse_settings = {
                        'http_url': self._settings.get('parse_http_url'),
                        'ws_url': self._settings.get('parse_ws_url'),
                        'app_id': self._settings.get('parse_app_id'),
                        'js_key': self._settings.get('parse_js_key'),
                        'master_key': self._settings.get('parse_master_key')
                    }
                    
                    # Only initialize ParseGateway if required parameters are present
                    if all(parse_settings[key] for key in ['http_url', 'ws_url', 'app_id', 'js_key']):
                        self._live_db = ParseGateway(
                            app=self,
                            _id="parse_gateway",
                            title="Parse Server Gateway",
                            http_url=parse_settings['http_url'],
                            ws_url=parse_settings['ws_url'],
                            app_id=parse_settings['app_id'],
                            js_key=parse_settings['js_key'],
                            master_key=parse_settings['master_key']
                        )
                        
                        # Connect to ParseGateway
                        await self._live_db.connect()
                        logger.info("ParseGateway initialized and connected successfully")
                    else:
                        logger.debug("ParseGateway not initialized: missing required settings")
                except Exception as e:
                    logger.error(f"Failed to initialize ParseGateway: {str(e)}")
                    self._live_db = None
            
            startup_tasks.append(initialize_parse_gateway())
        
        # Initialize RestApiServer if settings are available
        if self._rest_api_server is None and self._settings.get("rest_api_server_host") is not None:
            async def initialize_rest_api_server():
                try:
                    self._rest_api_server = RestApiServer(
                        _id="rest_api_server",
                        host=self._settings.get("rest_api_server_host"),
                        port=self._settings.get("rest_api_server_port"),
                        app=self
                    )
                    await self._rest_api_server.start_server()
                    logger.info("RestApiServer initialized successfully")
                except Exception as e:
                    logger.error(f"Failed to initialize RestApiServer: {str(e)}")
            
            startup_tasks.append(initialize_rest_api_server())
        
        # Initialize DataBase if settings are available
        if self._db is None:
            if self._settings.get("mongodb_connection_string") is not None:
                async def initialize_mongodb_gateway():
                    try:
                        self._db = MongoDBGateway(
                            _id="mongodb_gateway",
                            connection_string=self._settings.get("mongodb_connection_string"),
                            database_name=self._settings.get("mongodb_database_name"),
                            app=self
                        )
                        
                        # Connect to MongoDBGateway
                        await self._db.connect()
                        logger.info("MongoDBGateway initialized and connected successfully")
                    except Exception as e:
                        logger.error(f"Failed to initialize MongoDBGateway: {str(e)}")
                
                startup_tasks.append(initialize_mongodb_gateway())
        
        # Run all startup tasks concurrently
        if startup_tasks:
            try:
                # Use asyncio.gather for concurrent execution
                await asyncio.gather(*startup_tasks, return_exceptions=True)
            except Exception as e:
                logger.error(f"Error during concurrent startup: {str(e)}")
        
        super().start()  # Start the thread 
        
        # Create background task for app updates
        update_task = asyncio.create_task(self.update())
        self._background_tasks.add(update_task)
        update_task.add_done_callback(self._background_tasks.discard)

    def stop(self) -> None:
        """Stop the application"""
        try:
            if self._event_loop is not None:
                logger.info("Stopping server loop for app with endpoint: " + self.endpoint)
                self._event_loop.call_soon_threadsafe(self._event_loop.stop)

            # Stop secondary event loop if it exists
            if self._secondary_event_loop is not None:
                logger.info("Stopping secondary event loop")
                self._secondary_event_loop.call_soon_threadsafe(self._secondary_event_loop.stop)

            # Cancel all background tasks
            if hasattr(self, '_background_tasks'):
                for task in self._background_tasks:
                    if not task.done():
                        task.cancel()

            # Disconnect LiveDBGateway if it exists
            if self._live_db is not None:
                try:
                    if self._event_loop is not None:
                        asyncio.run_coroutine_threadsafe(self._live_db.disconnect(), self._event_loop)
                    else:
                        asyncio.run(self._live_db.disconnect())
                    logger.info("LiveDBGateway disconnected")
                except Exception as e:
                    logger.error(f"Error disconnecting LiveDBGateway: {str(e)}")

            if self._rest_api_server is not None:
                self._rest_api_server.stop()
        
            self._socket_server.stop()
            # Remove self from instances list
            if self in self.instances:
                self.instances.remove(self)

        except Exception as e:
            logger.error(f"Failed to stop ScenarioApp: {str(e)}")

    def run(self):
        """Run the application in a separate thread."""
        try:
            self._event_loop.run_forever()
        except Exception as e:
            logger.error(f"Error in app thread: {str(e)}")
        finally:
            if self._event_loop is not None:
                self._event_loop.close()
            logger.info("App thread closed")

    def _create_task(self, func: Callable, return_result: bool = True, event_loop: Optional[asyncio.AbstractEventLoop] = None) -> Any:
        """Create a task with proper thread-safe logic
        
        Args:
            func: Coroutine function to create task for
            return_result: Whether to wait for and return the result
            event_loop: Optional specific event loop (deprecated - use main loop)
            
        Returns:
            Task result if return_result=True, otherwise the Future/Task object
        """
        try:
            logger.debug(f"Creating task: {func}")
            
            # Determine which event loop to use
            current_thread_id = get_ident()
            
            # Check if we're in the event loop thread
            same_thread = (
                self._event_loop_thread_id is not None and
                self._event_loop_thread_id == current_thread_id
            )
            
            # Use main event loop for all operations (simplified approach)
            target_loop = event_loop if event_loop is not None else self._event_loop
            
            if same_thread and target_loop == self._event_loop:
                logger.debug("Creating task in main event loop thread")
                # We're in the same thread as the event loop
                if return_result:
                    # Use secondary event loop to avoid deadlock while still returning result
                    logger.debug("Using secondary event loop for blocking call from main thread")
                    secondary_loop = self._ensure_secondary_loop()
                    return asyncio.run_coroutine_threadsafe(func, secondary_loop).result()
                else:
                    # Just create task in main loop for non-blocking calls
                    task = target_loop.create_task(func)
                    # Track background tasks to prevent garbage collection
                    if hasattr(self, '_background_tasks'):
                        self._background_tasks.add(task)
                        task.add_done_callback(self._background_tasks.discard)
                    return task
            else:
                logger.debug("Creating task from different thread using run_coroutine_threadsafe")
                # We're in a different thread, safe to use run_coroutine_threadsafe
                if return_result:
                    logger.debug(f"Running task in target event loop: {func}")
                    return asyncio.run_coroutine_threadsafe(func, target_loop).result()
                else:
                    future = asyncio.run_coroutine_threadsafe(func, target_loop)
                    return future
            
        except Exception as e:
            logger.error(f"Failed to create task: {str(e)}")
            return None

    def _ensure_secondary_loop(self) -> asyncio.AbstractEventLoop:
        """Lazily create and start secondary event loop for blocking calls from main thread"""
        if self._secondary_event_loop is None or not self._secondary_loop_thread.is_alive():
            logger.debug("Creating secondary event loop for blocking calls")
            
            def _run_secondary_loop():
                """Run secondary event loop in separate thread"""
                try:
                    self._secondary_event_loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(self._secondary_event_loop)
                    logger.debug("Secondary event loop started")
                    self._secondary_event_loop.run_forever()
                except Exception as e:
                    logger.error(f"Error in secondary event loop: {str(e)}")
                finally:
                    logger.debug("Secondary event loop stopped")
            
            # Create and start secondary loop thread
            self._secondary_loop_thread = Thread(target=_run_secondary_loop, daemon=True, name="SecondaryEventLoop")
            self._secondary_loop_thread.start()
            
            # Wait a bit for the loop to be created
            import time
            time.sleep(0.1)
            
        return self._secondary_event_loop

    async def create_task_async(self, func: Callable) -> Any:
        """Create and await a task asynchronously (safe to use from event loop thread)
        
        Args:
            func: Coroutine function to create task for
            
        Returns:
            The result of the coroutine
        """
        try:
            logger.debug(f"Creating async task: {func}")
            
            # Always create and await the task properly in async context
            task = asyncio.create_task(func)
            
            # Track background tasks to prevent garbage collection during execution
            if hasattr(self, '_background_tasks'):
                self._background_tasks.add(task)
                task.add_done_callback(self._background_tasks.discard)
            
            # Await and return the result
            return await task
            
        except Exception as e:
            logger.error(f"Failed to create async task: {str(e)}")
            raise

    def create_background_task(self, coro: Coroutine, name: Optional[str] = None) -> asyncio.Task:
        """Create a background task that won't be garbage collected
        
        Args:
            coro: Coroutine to run as background task
            name: Optional name for the task
            
        Returns:
            asyncio.Task: The created task
        """
        try:
            if self._event_loop is None:
                raise RuntimeError("Event loop not initialized")
                
            # Create the task
            if name:
                task = self._event_loop.create_task(coro, name=name)
            else:
                task = self._event_loop.create_task(coro)
            
            # Track the task to prevent garbage collection
            if not hasattr(self, '_background_tasks'):
                self._background_tasks = set()
            
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)
            
            logger.debug(f"Created background task: {name or 'unnamed'}")
            return task
            
        except Exception as e:
            logger.error(f"Failed to create background task: {str(e)}")
            raise

    async def run_in_executor(self, func: Callable, *args, **kwargs) -> Any:
        """Run a function in the executor"""
        try:
            # Use the current running loop instead of self._event_loop to avoid cross-loop issues
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, lambda: func(*args, **kwargs))
        except Exception as e:
            logger.error(f"Failed to run in executor: {str(e)}")
            return None

    async def destroy(self) -> int:
        """Destroy the application
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Disconnect LiveDBGateway if it exists
            if self._live_db is not None:
                try:
                    if self._event_loop is not None:
                        self._create_task(self._live_db.disconnect())
                    else:
                        await self._live_db.disconnect()
                    logger.info("LiveDBGateway disconnected during destroy")
                except Exception as e:
                    logger.error(f"Error disconnecting LiveDBGateway during destroy: {str(e)}")
                    
            self._socket_server.stop()
            self.active = False
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to destroy ScenarioApp: {str(e)}")
            return StatusCode.FAILURE

    async def get_lock(self) -> Lock:
        """Get the application lock
        
        Returns:
            Lock: The application lock object
        """
        return self._lock

    async def get_system(self) -> Any:
        """Get the system object
        
        Returns:
            Any: The system object or None
        """
        return self._system

    async def get_socket_server(self) -> Optional[Any]:
        """Get socket server instance
        
        Returns:
            SocketServer instance or None if not found
        """
        return self._socket_server

    async def get_settings(self) -> Dict:
        """Get application settings
        
        Returns:
            Dict: Application settings dictionary
        """
        return self._settings

    async def get_live_db_gateway(self) -> Optional[Any]:
        """Get the LiveDBGateway instance
        
        Returns:
            LiveDBGateway instance or None if not initialized
        """
        return self._live_db

    async def get_rest_api_server(self) -> Optional[RestApiServer]:
        """Get the RestApiServer instance
        
        Returns:
            RestApiServer instance or None if not initialized
        """
        return self._rest_api_server
    
    async def update_live_db_data(self, data: Dict = {}) -> Optional[str]:
        """Update LiveDB data - delegates to LiveDBGateway
        
        Args:
            data: Data to update
            
        Returns:
            Optional[str]: Result from LiveDBGateway or None on error
        """
        try:
            if self._live_db is not None:
                return await self._live_db.update_live_db_data(data)
            return None
        except Exception as e:
            logger.error(f"Failed to update LiveDB data: {str(e)}")
            return None

    #TODO: add parse alert
    async def alert(self, alert_id: Optional[str] = None, level: Optional[int] = None,
             message: Optional[str] = None, obj: Optional[Any] = None) -> int:
        """Send an alert
        
        Args:
            alert_id: Unique alert identifier
            level: Alert severity level
            message: Alert message
            obj: Associated object
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            data = {
                "type": "alert",
                "last_occurance": datetime.datetime.now().strftime("%Y/%m/%d %H:%M:%S"),
                "level": level,
                "alert_id": alert_id,
                "message": message,
                "alert_object": obj,
                "name": self.id
            }

            if alert_id not in self._alert_register:
                self._alert_register[alert_id] = {
                    "first_occurance": data["last_occurance"],
                    "count": 0
                }

            self._alert_register[alert_id]["count"] += 1
            self._alert_register[alert_id].update(data)

            # Notify scripts
            for script in self._obj_container["script"].values():
                if hasattr(script, "alert") and script.alert is not None:
                    if asyncio.iscoroutinefunction(script.alert):
                        await script.alert(data)
                    else:
                        script.alert(data)

            logger.warning(f"SYSTEM ALERT: {self._alert_register[alert_id]}")
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to send alert: {str(e)}")
            return StatusCode.FAILURE

    async def cache_file(self, file: Optional[str] = None, target_folder: str = "/mnt/ssd") -> Optional[str]:
        """Cache a file by copying it to target location if needed
        
        Args:
            file: Path to source file
            target_folder: Destination folder path
            
        Returns:
            Path to cached file or original file path on error
        """
        try:
            if file is None:
                return file

            file_name = os.path.basename(file)
            target_path = os.path.join(target_folder, file_name)

            # Check if copy needed
            needs_copy = (
                not os.path.exists(target_path) or
                (os.path.exists(target_path) and os.path.getsize(file) != os.path.getsize(target_path))
            )

            if needs_copy:
                # Use run_in_executor for file operations to avoid blocking
                await self.run_in_executor(shutil.copy2, file, target_folder)
                logger.info(f"File {file_name} copied to {target_folder}")
            else:
                logger.info(f"File {file_name} already exists in {target_folder} with same size")

            return target_path

        except Exception as e:
            logger.error(f"Failed to cache file: {str(e)}")
            return file

    #-------- OBJECTS: GET, ADD, REMOVE --------
    def _add_object(self, obj: Optional[Any] = None, obj_type: Optional[str] = None) -> int:
        """Add an object to the container"""
        try:
            if obj is not None and obj_type is not None:
                if obj_type not in self._obj_container:
                    self._obj_container[obj_type] = {}
                    self._obj_container[obj_type][obj.id] = obj
                else:
                    self._obj_container[obj_type][obj.id] = obj
                logger.debug(f"Added object {obj.id} of type {obj_type}")
                return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to add object: {str(e)}")
            return StatusCode.FAILURE
    
    async def add_object(self, obj: Optional[Any] = None, obj_type: Optional[str] = None) -> int:
        """Add an object to the container
        
        Args:
            obj: Object to add
            obj_type: Type of object
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if obj is not None and obj_type is not None:
                self._add_object(obj=obj, obj_type=obj_type)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to add object: {str(e)}")
            return StatusCode.FAILURE

    async def add_object_from_module(self, module_name: Optional[str] = None, cls: Optional[str] = None,
                   args: list = [], kwargs: Dict = {}) -> int:
        """Load a Python module dynamically
        
        Args:
            module_name: Name of module to import
            cls: Class name to instantiate
            args: Positional arguments for class constructor
            kwargs: Keyword arguments for class constructor
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if cls != "System":
                logger.info(f"Initializing: {cls}")
                # Use run_in_executor for module loading to avoid blocking
                module = await self.run_in_executor(import_module, module_name)
                package = getattr(module, cls)
                obj = package(app=self, *args, **kwargs)
                await self.add_object(obj=obj, obj_type=obj.type)
                return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to load module {module_name}: {str(e)}")
            return StatusCode.FAILURE

    async def get_object(self, _id: Optional[str] = None, obj_type: Optional[str] = None) -> Any:
        """Get an object by ID and type
        
        Args:
            _id: Object identifier
            obj_type: Type of object
            
        Returns:
            Object instance or None if not found
        """
        try:
            if _id is None:
                return None

            if obj_type is not None:
                # Check specific container
                if obj_type in self._obj_container and _id in self._obj_container[obj_type]:
                    return self._obj_container[obj_type][_id]

                # Check special cases
                if obj_type == "system" and self._system and _id == self._system.id:
                    return self._system
                if obj_type == "scenario_app" and _id == self.id:
                    return self
            else:
                # Search all containers
                for container in self._obj_container.values():
                    if _id in container:
                        return container[_id]

                # Check special cases
                if self._system is not None and _id == self._system.id:
                    return self._system
                if _id == self.id:
                    return self
            
            return None

        except Exception as e:
            logger.error(f"Failed to get object: {str(e)}")
            return None

    async def remove_object(self, _id: Optional[str] = None, obj_type: Optional[str] = None) -> int:
        """Remove an object
        
        Args:
            _id: Object identifier
            obj_type: Type of object
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if _id is not None and obj_type is not None:
                # Check if object exists before trying to remove it
                if obj_type not in self._obj_container or _id not in self._obj_container[obj_type]:
                    logger.debug(f"Object {_id} of type {obj_type} already removed or doesn't exist")
                    return StatusCode.FAILURE
                
                # Get the object before removing it to access its URI
                obj = await self.get_object(_id=_id, obj_type=obj_type)
                # Remove from object container
                del self._obj_container[obj_type][_id]
                
                # Clean up LiveDB registry entry using LiveDBGateway
                if self._live_db is not None:
                    await self._live_db._cleanup_live_db_entry(obj)
                
                logger.debug(f"Successfully removed object {_id} of type {obj_type}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to remove object: {str(e)}")
            return StatusCode.FAILURE

    async def clear_objects(self) -> int:
        """Clear all objects and their LiveDB registry entries
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Clear LiveDB registry entries for all objects using LiveDBGateway
            if self._live_db is not None:
                for obj_type_dict in self._obj_container.values():
                    for obj in obj_type_dict.values():
                        await self._live_db._cleanup_live_db_entry(obj)
            
            # Clear all object containers
            for key in self._obj_container.keys():
                self._obj_container[key] = {}
                
            logger.debug("Cleared all objects and LiveDB registry entries")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to clear objects: {str(e)}")
            return StatusCode.FAILURE

    async def get_all_objects(self, obj_type: Optional[str] = None) -> List[Any]:
        """Get all objects of a type
        
        Args:
            obj_type: Type of objects to get
            
        Returns:
            List of objects
        """
        try:
            data = []
            
            if obj_type in self._obj_container:
                for value in self._obj_container[obj_type].values():
                    data.append(value)
                    
            return data

        except Exception as e:
            logger.error(f"Failed to get all objects: {str(e)}")
            return []

    async def get_missing_objects(self, subscriptions: List[str]) -> List[str]:
        """Check if objects are missing
        
        Args:
            subscriptions: List of object IDs
            
        Returns:
            List[str]: List of missing object IDs
        """
        try:
            missing_objects = []

            logger.info(f"subscriptions: {subscriptions}")
            for subscription in subscriptions:
                obj = await self.get_object(_id=subscription)
                if obj is None:
                    missing_objects.append(subscription)

            return missing_objects
        except Exception as e:
            logger.error(f"Failed to check missing objects: {str(e)}")
            return subscriptions  # Return all as missing on error

    async def get_selected_script(self) -> Optional[Dict]:
        """Get the currently selected script data
        
        Returns:
            Script data dictionary or None on error
        """
        try:
            if self._selected_script is None:
                return {
                    "selected_script": {},
                    "element": {},
                    "act": {}
                }

            # Get extended data asynchronously if available
            if hasattr(self._selected_script, 'get_extended_data'):
                if asyncio.iscoroutinefunction(self._selected_script.get_extended_data):
                    extended_data = await self._selected_script.get_extended_data()
                else:
                    extended_data = self._selected_script.get_extended_data()
            else:
                extended_data = {}

            script = {
                "selected_script": extended_data,
                "element": {},
                "act": {}
            }

            script["act"] = script["selected_script"].get("acts", {})

            for group in script["selected_script"].get("groups", {}).values():
                script["element"].update(group.get("elements", {}))

            return script

        except Exception as e:
            logger.error(f"Failed to get selected script: {str(e)}")
            return None
    
    async def get_client_data(self) -> Optional[Dict]:
        """Get the available scripts
        
        Returns:
            Script data dictionary or None on error
        """
        try:
            # Simple version first to debug
            selectable_scripts = self._settings.get('selectable_scripts')

            live_db_settings = {
                'url': self._settings.get('parse_http_url'),
                'ws_url': self._settings.get('parse_ws_url'),
                'app_id': self._settings.get('parse_app_id'),
                'js_key': self._settings.get('parse_js_key'),
            }
            
            result = {"endpoint": self.endpoint, "selectable_scripts": selectable_scripts, "live_db_data": live_db_settings}
            
            return result
        except Exception as e:
            logger.error(f"Failed to get available scripts: {str(e)}")
            return {"error": str(e)}

    #-------- OBJECTS: GET, ADD, REMOVE --------

    @classmethod
    async def clear_instances(cls) -> int:
        """Clear all instances of ScenarioApp
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            for instance in cls.instances[:]:  # Copy list to avoid modification during iteration
                instance.stop()
            cls.instances.clear()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to clear instances: {str(e)}")
            return StatusCode.FAILURE

    async def add_path(self, path: Optional[str] = None) -> int:
        """Add a path to sys.path and track it
        
        Args:
            path: Directory path to add to Python path
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if path is not None:
                sys.path.append(path)
                os.environ['SCENARIO'] = path
                self._added_paths.append(path)
                logger.debug(f"Added path: {path}")
                return StatusCode.SUCCESS
            return StatusCode.FAILURE
        except Exception as e:
            logger.error(f"Failed to add path: {str(e)}")
            return StatusCode.FAILURE

    async def list_all_modules(self) -> Dict[str, List[str]]:
        """List all modules within scenario_async and added paths with their classes and functions
        
        Returns:
            Dictionary containing modules with their classes and functions organized by path
        """
        
        result = {
            "scenario_async": [],
            "added_paths": {}
        }
        
        try:
            # Get the current working directory (scenario_async)
            scenario_async_path = os.getcwd()
            
            # List modules in scenario_async directory (use executor for file I/O)
            result["scenario_async"] = await self.run_in_executor(self._discover_modules_in_path, scenario_async_path)
            
            # List modules in each added path
            for path in self._added_paths:
                if os.path.exists(path):
                    path_name = os.path.basename(path) or path
                    result["added_paths"][path_name] = await self.run_in_executor(self._discover_modules_in_path, path)
            
            logger.info(f"Module discovery completed. Found {len(result['scenario_async'])} modules in scenario_async")
            
        except Exception as e:
            logger.error(f"Failed to list modules: {str(e)}")
            result["error"] = str(e)
        
        return result
    
    def _discover_modules_in_path(self, path: str) -> List[Dict]:
        """Discover Python modules in a given path and extract their classes and functions
        
        Args:
            path: Directory path to search
            
        Returns:
            List of dictionaries containing module information with classes and functions
        """
        modules = []
        
        try:
            if not os.path.exists(path):
                return modules
            
            # Walk through the directory structure
            for root, dirs, files in os.walk(path):
                # Skip hidden directories and __pycache__
                dirs[:] = [d for d in dirs if not d.startswith('.') and d != '__pycache__']
                
                # Find Python modules (.py files) - skip packages for now
                for file in files:
                    if file.endswith('.py') and not file.startswith('__') and file != '__init__.py':
                        module_name = file[:-3]  # Remove .py extension
                        rel_path = os.path.relpath(root, path)
                        
                        # Build full module path
                        if rel_path == '.':
                            full_module_name = module_name
                            module_path = os.path.join(root, file)
                        else:
                            full_module_name = f"{rel_path.replace(os.sep, '.')}.{module_name}"
                            module_path = os.path.join(root, file)
                        
                        # Try to inspect the module using AST (safer - doesn't execute code)
                        try:
                            with open(module_path, 'r', encoding='utf-8') as f:
                                source = f.read()
                            
                            # Parse the source code into an AST
                            tree = ast.parse(source, filename=module_path)
                            
                            # Extract classes and functions from AST
                            classes = []
                            functions = []
                            
                            for node in ast.walk(tree):
                                if isinstance(node, ast.ClassDef) and not node.name.startswith('_'):
                                    classes.append(node.name)
                                elif isinstance(node, ast.FunctionDef) and not node.name.startswith('_'):
                                    functions.append(node.name)
                                elif isinstance(node, ast.AsyncFunctionDef) and not node.name.startswith('_'):
                                    functions.append(node.name)
                            
                            module_info = {
                                "name": full_module_name,
                                "classes": sorted(list(set(classes))),  # Remove duplicates
                                "functions": sorted(list(set(functions))),  # Remove duplicates
                                "path": module_path
                            }
                            
                            modules.append(module_info)
                                
                        except Exception as e:
                            # If module can't be loaded, still add it but without inspection
                            logger.debug(f"Could not inspect module {full_module_name}: {str(e)}")
                            module_info = {
                                "name": full_module_name,
                                "classes": [],
                                "functions": [],
                                "path": module_path,
                                "error": "Could not inspect module"
                            }
                            modules.append(module_info)
            
            return sorted(modules, key=lambda x: x["name"])
            
        except Exception as e:
            logger.error(f"Failed to discover modules in path {path}: {str(e)}")
            return modules

    