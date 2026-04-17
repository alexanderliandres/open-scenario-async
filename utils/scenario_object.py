from utils.socket_communication import send
from threading import Thread
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from typing import Optional, Dict, Any
import logging, asyncio

logger = setup_logger(__name__)

class ScenarioObject:
    """
    A proxy class that represents a Scenario object, either local or remote.
    
    This class handles communication and method invocation between objects that may be:
    - Inside the same Scenario app (local)
    - In different Scenario apps (remote)
    - Outside any Scenario app (external)
    """

    def __init__(self, uri: Optional[str] = None, app: Optional[Any] = None, 
                 obj_type: Optional[str] = None, obj_data: Optional[Dict] = None):
        """
        Initialize a ScenarioObject proxy.
        
        Args:
            uri: String identifier in format "id@ip:port" 
            app: Reference to parent Scenario app if any
            obj_type: Type identifier string for the object
            obj_data: Initial data dictionary for the object
        """
        self.uri = uri
        self.app = app
        self.type = obj_type
        self.data = obj_data
        
        # Parse URI into components
        self.id, self.ip, self.port, self.endpoint = self.__parse_uri(uri=uri)

    def __parse_uri(self, uri: Optional[str] = None):
        """Parse URI string into id, ip and port components"""
        # Default values
        if self.app is not None:
            ip = self.app._settings.get("socket_server_ip") if self.app is not None else "localhost"
            _id = None 
            port = self.app.port if self.app is not None else 5555
            endpoint = f"{ip}:{port}"
        else:
            ip = asyncio.run(self.app._settings).get("socket_server_ip") if self.app is not None else "localhost"
            _id = None 
            port = asyncio.run(self.app._settings).get("socket_server_port") if self.app is not None else 5555
            endpoint = f"{ip}:{port}"

        if isinstance(uri, str) and "@" in uri:
            # Parse URI in format "id@ip:port"
            uri_array = uri.split("@")
            _id = uri_array[0]
            ip = uri_array[1]

            # Check for port in ip section
            ip_array = ip.split(":")
            if isinstance(ip_array, list) and len(ip_array) == 2:
                ip = ip_array[0]
                port = int(ip_array[1])
                endpoint = f"{ip}:{port}"

        return _id, ip, port, endpoint

    def __str__(self):
        """String representation shows current data"""
        try:
            # Create a new event loop for this thread if needed
            # Run get_data synchronously

            return str(self.data)
        except Exception as e:
            logger.error(f"Error in __str__: {str(e)}")
            return str(self.data)

    async def get_data(self):
        """Get current object data, updating type if needed"""
        try:
            self.data = await self.async_call("get_data")
        except Exception as e:
            logger.warning(f"get_data failed for {self.id}: {str(e)}")

        if isinstance(self.data, dict):
            # Update type from data if not set
            if self.type is None and self.data.get("type") is not None:
                self.type = self.data.get("type")

        return self.data

    async def subscribe(self, obj_uri=None, condition_value=None):
        """Subscribe to get notifications from another object"""
        try:
            #result = await self.async_call("subscribe", obj_data=obj_data, condition_value=condition_value)
            result = await self.async_call("subscribe",
                obj_uri=obj_uri, 
                condition_value=condition_value
            )

            # Set up watchdog for remote objects
            if result == StatusCode.SUCCESS:    
                if not self._is_local_object() and self.app is not None and self.app.watchdog is not None:
                    logger.info(f"Registered notification receiver: {self.id} --> {obj_data.get('id')}")
                    self.app.watchdog.add_remote_subscription(remote_uri=self.uri)

            return result
        except Exception as e:
                logger.error(f"Error in unsubscribe: {str(e)}")
                return StatusCode.FAILURE
    
    async def unsubscribe(self, obj_uri=None):
        """Unsubscribe from receiving notifications"""
        try:
            #result = await self.async_call("unsubscribe", obj_data=obj_data)
            result = await self.async_call("unsubscribe", obj_uri=obj_uri)
            if result == StatusCode.SUCCESS:
                if self.app is not None and self.app.watchdog is not None and not self._is_local_object():
                    # Clean up watchdog for remote objects
                    subscribers = await self.async_call("get_subscribers", endpoint=self.app.endpoint)
                    if len(subscribers) == 0:
                        self.app.watchdog.remove_remote_subscription(remote_uri=self.uri)
            
            return result

        except Exception as e:
            logger.error(f"Error in unsubscribe: {str(e)}")
            return StatusCode.FAILURE

    async def update(self):
        """Update object data"""
        self.data = await self.async_call("update")
        return self.data
    
    async def async_call(self, func_name: str, *args, **kwargs) -> Any:
        """Execute an async  function call either locally or remotely
        
        Args:
            func_name: Name of the remote function to call
            *args: Positional arguments to pass to the function
            **kwargs: Keyword arguments to pass to the function
            
        Returns:
            Result from the async function call
        """
        try:
            if self._is_local_object():
                obj = await self.app.get_object(obj_type=self.type, _id=self.id)
                func = getattr(obj, func_name)
                if asyncio.iscoroutinefunction(func):
                    return await func(*args, **kwargs)
                else:
                    return await self.app.run_in_executor(None, func, *args, **kwargs)
            else:
                # Prepare data for remote call
                data = self._prepare_remote_data(func_name, args, kwargs)
                # Send request to remote object using socket communication
                return await send(
                    ip=self.ip,
                    port=self.port, 
                    data=data,
                    convert_response=True
                )
            
        except Exception as e:
            logger.error(f"{self.uri}: Async call failed for {func_name}: {str(e)}")
            return None

    def __getattr__(self, name):
        """
        Dynamic method dispatch that routes calls either locally or remotely.
        
        For local objects (same app), calls are routed directly.
        For remote objects, calls are sent via TCP socket.
        """
        logger.debug(f"Getting attribute: {name}")
        if self.ip is None:
            return None

        if self._is_local_object():
            return self._handle_local_call(name)

        if self.port is not None:
            return self._handle_remote_call(name)

        return None

    def _is_local_object(self):
        """Check if this is a local object within the same app"""
        if self.app is not None:
            local_ips = [self.app.ip, "127.0.0.1", "localhost"]
            return (self.ip in local_ips) and (int(self.port) == int(self.app.port)) and (isinstance(self.type, str))

        return False

    def _handle_local_call(self, name):
        """Handle method calls for local objects"""
        obj = self.app.get_object(obj_type=self.type, _id=self.id)
        
        def local_func(*args, **kwargs):
            func = getattr(obj, name)
            if asyncio.iscoroutinefunction(func):
                if self.app is not None:
                    return self.app.create_task(func(*args, **kwargs))
                else:
                    return asyncio.run(func(*args, **kwargs))
            return func(*args, **kwargs)
            
        return local_func

    def _handle_remote_call(self, name):
        """Handle method calls for remote objects via socket"""
        def remote_func(*args, **kwargs):
            data = self._prepare_remote_data(name, args, kwargs)
            if self.app is not None:
                return self.app._create_task(self._execute_remote_call(data), return_result=True)
            else:
                # If no app available, create a new event loop if not running
                try:
                    loop = asyncio.get_running_loop()
                    # If we're in a running loop, create a task
                    return asyncio.create_task(self._execute_remote_call(data))
                except RuntimeError:
                    # No running loop, create new one
                    return asyncio.run(self._execute_remote_call(data))
        return remote_func

    def _prepare_remote_data(self, name, args, kwargs):
        """Prepare data payload for remote call"""
        return {
            "id": self.id,
            "ip": self.ip,
            "uri": self.uri, 
            "type": self.type,
            "function_name": name,
            "args": args,
            "kwargs": kwargs
        }

    async def _execute_remote_call(self, data):
        """Execute the remote function call"""
        try:
            logger.debug(f"Executing remote call: {data}")
            
            result = await send(
                    data=data,
                    ip=self.ip,
                    port=self.port,
                    convert_response=True
                )
                
            logger.debug(f"Result: {result}")
            return result
        except Exception as e:
            logger.error(f"Remote call failed: {str(e)}")
            return StatusCode.FAILURE
