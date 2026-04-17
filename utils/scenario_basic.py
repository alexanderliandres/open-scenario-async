import uuid, json, asyncio, datetime, inspect
from typing import Dict, Any, Callable, List, Optional, Union, TypeVar, cast, Awaitable, Coroutine
from enum import IntEnum, auto
from utils.scenario_object import ScenarioObject
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from threading import Thread

logger = setup_logger(__name__)

# Type variable for self-referential typing
T = TypeVar('T', bound='ScenarioBasic')

class ScenarioBasic:
    """
    Base class for all objects in the SCENARIO framework.
    
    This class provides common functionality for:
    - State management
    - Notifications
    - Actions
    - Initialization
    - Lifecycle management
    - Communication between objects
    """
    _action_registry = {}

    def __init__(self, init_function: Optional[Callable[[], int]] = None, **kwargs):
        """
        Initialize a basic scenario object with flexible parameters.
        
        Args:
            **kwargs: Arbitrary keyword arguments for initialization
        """
        # Set object properties
        self.id = kwargs.get('_id') or str(uuid.uuid4())
        self._parse_id = None
        self.description = kwargs.get('description') or ""
        self.app = kwargs.get('app')
        
        self.uri = None
        self.ip = None
        self.port = None
        self.endpoint = None
        
        ## Object metadata
        self.type = kwargs.get('type', "scenario_basic")
        self.sub_type = kwargs.get('sub_type')
        self.html = kwargs.get('html', "basic.html")
        self.img = kwargs.get('img', "basic.png")
        
        # State management
        self.state = None
        self.state_indicators: Dict[str, Dict[str, Any]] = {}
        self.actions: Dict[str, Dict[str, Any]] = {}
        
        self._update_real_db = kwargs.get('update_real_db', True)
        
        # Notifications
        self._subscribers: Dict[str, Dict[str, Any]] = {}
        
        # Initialization
        self._init_task: Optional[asyncio.Task] = None
        self._init_result: Optional[int] = None
        self._init_function = init_function
        
        # Store any additional attributes from kwargs
        for key, value in kwargs.items():
            if not hasattr(self, key):
                setattr(self, key, value)
       
            
        if self.__class__.__name__ in self._action_registry:
            for action in self._action_registry[self.__class__.__name__]:
                # Create task to add action asynchronously
                self.add_action(**action)

        # Log creation
        logger.info(f"Created {self.type} object with ID: {self.id}")

    async def async_call(self, method: str, args: Optional[List[Any]] = None, 
                         kwargs: Optional[Dict[str, Any]] = None) -> int:
        """
        Call a method asynchronously.
        """
        try:
            return await getattr(self, method)(*(args or []), **(kwargs or {}))
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE
    
    # -----------Initialization-----------
    async def is_initiated(self) -> bool:
        """
        Check if this object has completed initialization.
        
        Returns:
            bool: True if initialization is complete, False otherwise
        """
        return self._init_result == StatusCode.SUCCESS    

    async def run_init(self, init_function: Union[Callable[[], int], Callable[[], Awaitable[int]]] = None, 
                      timeout: Optional[float] = None) -> int:
        """
        Run initialization asynchronously and wait for completion.
        Will retry initialization until successful or timeout occurs.
        
        Args:
            init_function: The initialization function to run (can be sync or async)
            timeout: Maximum time to wait in seconds (None for no timeout)
            
        Returns:
            int: StatusCode indicating success, failure, or timeout
        """
        async def async_init_wrapper() -> int:
            while True:  # Keep trying until successful
                try:
                    function = init_function or self._init_function
                        
                    await self.get_uri()
                    if asyncio.iscoroutinefunction(function):
                        # If init_function is already async
                        self._init_result = await function()
                    else:
                        # If init_function is sync, run it in a thread pool
                        self._init_result = await self.app.run_in_executor(function)
                    
                    # If result indicates success, break the retry loop
                    if self._init_result == StatusCode.SUCCESS:
                        logger.info(f"Initialization completed successfully for {self.id}")
                        return self._init_result
                    
                    # Otherwise log the error and continue retrying
                    logger.warning(f"Initialization returned error {self._init_result} for {self.id}, retrying...")
                    await asyncio.sleep(1)  # Wait before retrying
                        
                except Exception as e:
                    self._init_result = StatusCode.FAILURE
                    logger.error(f"Initialization failed for {self.id}: {str(e)}, retrying...")
                    await asyncio.sleep(1)  # Wait before retrying
        
        try:
            # Create and start the task
            logger.debug(f"Started async initialization for {self.id}")
            self._init_result = None
            self.init_task = async_init_wrapper()
            
            # Wait for initialization to complete
            if timeout is not None:
                try:
                    await asyncio.wait_for(self.init_task, timeout)
                except asyncio.TimeoutError:
                    logger.warning(f"Initialization timeout for {self.id}")
                    return StatusCode.TIMEOUT
            else:
                await self.init_task
                
            return self._init_result or StatusCode.FAILURE
            
        except Exception as e:
            logger.error(f"Error during initialization of {self.id}: {str(e)}")
            return StatusCode.FAILURE
    
    # -----------Initialization-----------
    
    # -----------Destruction-----------
    async def destroy(self) -> int:
        """
        Destroy this object and remove it from the application.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        
        if not self.app:
            logger.warning(f"Cannot destroy {self.id}: no application reference")
            return StatusCode.FAILURE
        try:
            await self.app.remove_object(_id=self.id, obj_type=self.type)
            logger.debug(f"Successfully destroyed {self.id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Error destroying {self.id}: {str(e)}")
            return StatusCode.FAILURE
    # -----------Destruction-----------
    
    # ----------- Task Management-----------
    def _create_task(self, coro: Coroutine, return_result: bool = False, run_threadsafe: bool = False, 
                    event_loop: Optional[asyncio.AbstractEventLoop] = None) -> asyncio.Task:
        """Create a task from a coroutine."""
        if event_loop is not None:
            return event_loop.create_task(coro)
        if self.app is not None:    
            return self.app._create_task(coro, return_result=return_result)
        else:
            return asyncio.create_task(coro)
    # ----------- Task Management-----------


    # -----------State Management-----------
    async def add_state_indicator(self, _id: str, value: Any, title: Optional[str] = None) -> int:
        """
        Add a state indicator to track important state.
        
        Args:
            _id: Unique identifier for the indicator
            value: Initial value of the indicator
            title: Display title for the indicator
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            self.state_indicators[_id] = {
                "value": value,
                "title": title or _id
            }
            logger.debug(f"Added state indicator '{_id}' to {self.id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Error adding state indicator '{_id}' to {self.id}: {str(e)}")
            return StatusCode.FAILURE
    
    async def update_state_indicator(self, _id: str, value: Any) -> int:
        """
        Update the value of a state indicator.
        
        Args:
            _id: Identifier of the indicator to update
            value: New value for the indicator
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if _id in self.state_indicators:
                self.state_indicators[_id]["value"] = value
                logger.debug(f"Updated state indicator '{_id}' to {value} in {self.id}")
                return StatusCode.SUCCESS
            else:
                logger.warning(f"Attempted to update non-existent state indicator '{_id}' in {self.id}")
                return StatusCode.FAILURE
        except Exception as e:
            logger.error(f"Error updating state indicator '{_id}' in {self.id}: {str(e)}")
            return StatusCode.FAILURE

    @staticmethod
    def _register_action(title: str = "do something", description: str = "", args: List[str] = None, kwargs: Dict[str, Any] = None):
        """
        Decorator to register an action on a ScenarioBasic class.
        
        Args:
            title: Display title for the action
            description: Description of what the action does
            args: List of argument names required by the action
            kwargs: Dictionary of keyword argument names and default values
            
        Returns:
            Callable: Decorator function that registers the action
        """
        # Use empty lists/dicts as defaults to avoid mutable default argument issues
        if args is None:
            args = []
        if kwargs is None:
            kwargs = {}
            
        def decorator(func):
            # Get the class name from the function's qualified name
            class_name = func.__qualname__.split(".")[0]
            
            # Initialize registry entry for this class if needed
            if class_name not in ScenarioBasic._action_registry:
                ScenarioBasic._action_registry[class_name] = []

            # Register the action
            ScenarioBasic._action_registry[class_name].append({
                "method": func,
                "title": title,
                "description": description,
                "args": args,
                "kwargs": kwargs
            })

            def decorator_2(*args, **kwargs):
                return func( *args, **kwargs)

            return decorator_2

        return decorator
    
    def _add_action(self, _id: str = None, method: Callable = None, title: str = "", description: Optional[str] = None, 
                  args: Optional[List[str]] = None, kwargs: Optional[Dict[str, Any]] = None, color: Optional[str] = None) -> int:
        """
        Register an action that can be performed on this object.
        
        Args:
            _id: Custom ID for the action (defaults to method name)
            method: The method to call when the action is performed
            title: Display title for the action
            description: Description of what the action does
            args: List of argument names required by the action
            kwargs: Dictionary of keyword arguments and default values
            color: UI color for the action button
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if method is None:
                logger.error(f"Cannot add action to {self.id}: method is required")
                return StatusCode.FAILURE
                
            action_id = method.__name__ if _id is None else _id
            self.actions[action_id] = {
                "method": method,
                "title": title,
                "description": description or title,
                "args": args or [],
                "kwargs": kwargs or {},
                "color": color or "blue"
            }
            logger.debug(f"Added action '{action_id}' to {self.id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Error adding action to {self.id}: {str(e)}")
            return StatusCode.FAILURE
    
    async def add_action(self, _id: str = None, method: Callable = None, title: str = "", description: Optional[str] = None, 
                  args: Optional[List[str]] = None, kwargs: Optional[Dict[str, Any]] = None, color: Optional[str] = None) -> int:
        return self._add_action(_id, method, title, description, args, kwargs, color)
    
    async def get_actions(self) -> Dict[str, Dict[str, Any]]:
        """
        Get all registered actions for this object.
        
        Returns:
            Dict[str, Dict[str, Any]]: Dictionary of registered actions with method names
        """
        try:
            actions = {}
            for action_id, action in self.actions.items():
                action_copy = action.copy()
                action_copy['method_name'] = action['method'].__name__
                del action_copy['method']
                actions[action_id] = json.loads(json.dumps(action_copy))
            return actions
        except Exception as e:
            logger.error(f"Error getting actions for {self.id}: {str(e)}")
            return {}
        

    async def remove_action(self, method: Optional[Callable] = None, _id: Optional[str] = None) -> int:
        """
        Remove a registered action from this object.
        
        Args:
            method: The method to remove (optional)
            _id: The action ID to remove (optional)
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Get action ID from method name if not provided
            if _id is None and method is not None:
                _id = method.__name__
            
            if _id is None:
                logger.warning(f"{self.id}: Cannot remove action without method or ID")
                return StatusCode.FAILURE

            # Remove action if it exists
            if _id in self.actions:
                del self.actions[_id]
                logger.debug(f"Removed action '{_id}' from {self.id}")
                return StatusCode.SUCCESS
            
            logger.warning(f"{self.id}: Action '{_id}' not found")
            return StatusCode.FAILURE

        except Exception as e:
            logger.error(f"Error removing action '{_id}': {str(e)}")
            return StatusCode.FAILURE
    # -----------State Management-----------

    # -----------Subscription and Notification-----------
    
    async def subscribe(self, obj_uri: Optional[str] = None, condition_value: Optional[str] = None) -> int:
        """
        Register an object to receive notifications from this object.
        
        Args:
            obj_uri: URI of the object to subscribe
            condition_value: Optional condition value for filtered notifications
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if not obj_uri:
                logger.warning(f"{self.id}: Cannot subscribe without valid object URI")
                return StatusCode.FAILURE

            # Normalize condition value
            if condition_value is not None:
                condition_value = str(condition_value).lower()

            # Resolve type for local objects so async_call can dispatch directly
            obj_type = None
            if self.app is not None:
                obj_id = obj_uri.split("@")[0] if "@" in obj_uri else obj_uri
                local_obj = await self.app.get_object(_id=obj_id)
                if local_obj is not None:
                    obj_type = getattr(local_obj, "type", None)

            # Create new subscriber object
            new_obj = {
                "object": ScenarioObject(app=self.app, uri=obj_uri, obj_type=obj_type),
                "condition": condition_value
            }
            
            if not new_obj.get("object").ip or not new_obj.get("object").id:
                logger.warning(f"{self.id}: Cannot subscribe object without valid IP and ID")
                return StatusCode.FAILURE

            # Check for duplicate subscriptions
            if new_obj.get("object").uri in self._subscribers:
                logger.debug(f"{self.id}: Object with URI {obj_uri} is already registered")
                return StatusCode.SUCCESS

            # Register the new subscriber
            self._subscribers[new_obj.get("object").uri] = new_obj
            logger.debug(f"{await self.get_uri()}: Successfully registered subscriber {obj_uri}")
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Error subscribing object: {str(e)}")
            return StatusCode.FAILURE
    
    async def unsubscribe(self, obj_uri: Optional[str] = None) -> int:
        """
        Unregister an object from receiving notifications.
        
        Args:
            obj_uri: URI of the object to unsubscribe
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if not obj_uri:
                logger.warning(f"{self.id}: Cannot unsubscribe without valid object URI")
                return StatusCode.FAILURE
            
            if obj_uri in self._subscribers:
                del self._subscribers[obj_uri]
                logger.info(f"{self.id}: Successfully unregistered subscriber {obj_uri}")
                return StatusCode.SUCCESS
                    
            logger.warning(f"{self.id}: Object with URI {obj_uri} not found in subscriber list")
            return StatusCode.FAILURE

        except Exception as e:
            logger.error(f"{self.id}: Error unsubscribing object: {str(e)}")
            return StatusCode.FAILURE
    
    async def get_subscribers(self, endpoint: str = None) -> List[Dict[str, Any]]:
        """
        Get all registered subscribers.
        
        Args:
            endpoint: Optional endpoint filter
            
        Returns:
            List[Dict[str, Any]]: List of registered subscribers    
        """
        try:
            if endpoint is None:
                return list(self._subscribers.values())
            
            result = []
            for item in self._subscribers.values():
                if item.get("object").endpoint == endpoint:
                    result.append(item)
            return result
        except Exception as e:
            logger.error(f"Error getting subscribers for {self.id}: {str(e)}")
            return []

    async def notify(self, subject: str, condition_value: Optional[str] = None) -> int:
        """
        Send a notification about an action.
        
        Args:
            subject: The subject being notified about
            condition_value: Optional value for conditional notifications
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if not self.app:
                logger.warning(f"Cannot send notification from {self.id}: no application reference")
                return StatusCode.FAILURE
                
            result = StatusCode.SUCCESS
            # Iterate through all subscribers and send notifications
            for subscriber in self._subscribers.values():
                if condition_value is None or subscriber.get("condition") == condition_value.lower():
                    result = await subscriber["object"].async_call("handle_notification", subject=subject, obj_data=await self.get_data())

            logger.debug(f"Sent notification about '{subject}' from {self.id}")
            return result
        except Exception as e:
            logger.error(f"Error sending notification from {self.id}: {str(e)}")
            return StatusCode.FAILURE
    
    async def handle_notification(self, subject: str, obj_data: Optional[Dict[str, Any]] = None) -> int:
        """
        Handle a received notification.
        
        Args:
            subject: The subject that triggered the notification
            obj_data: Optional data associated with the notification
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            logger.debug(f"Handling notification '{subject}' in {self.id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Error handling notification '{subject}' in {self.id}: {str(e)}")
            return StatusCode.FAILURE
    # -----------Subscription and Notification-----------

    # -----------Serialization-----------
    async def to_dict(self) -> Dict[str, Any]:
        """
        Convert object attributes to a dictionary, excluding private and non-serializable attributes.
        
        Returns:
            Dict[str, Any]: Dictionary representation of serializable object attributes
        """
        result = {}

        def is_serializable(obj: Any) -> bool:
            """Check if an object can be serialized to JSON."""
            try:
                json.dumps({"test": obj})
                return True
            except (TypeError, OverflowError, ValueError):
                return False

        try:
            for key, value in self.__dict__.items():
                # Skip private attributes, self references, and special cases
                if (key.startswith('_') or value == self or key in ["app", "data", "init_task", "notifications"]):
                    continue

                # Handle different types
                if isinstance(value, datetime.datetime):
                    result[key] = value.isoformat()
                elif isinstance(value, (dict, list)):
                    # Recursively convert nested structures
                    if is_serializable(value):
                        result[key] = value
                elif is_serializable(value):
                    result[key] = value

        except Exception as e:
            logger.error(f"Error converting {self.id} to dict: {str(e)}")

        return result

    async def to_json(self) -> str:
        """
        Convert object to a JSON string representation.
        
        Returns:
            str: JSON string representation of serializable object attributes
        """
        try:
            data = await self.to_dict()
            return json.dumps(data, indent=2)
        except Exception as e:
            logger.error(f"Error converting {self.id} to JSON: {str(e)}")
            return "{}"
    # -----------Serialization-----------

    # -----------Data Management-----------
    async def get_data(self) -> Dict[str, Any]:
        """
        Get the current state data of this object.
        
        This method returns a dictionary containing the object's current state data,
        It uses to_dict() to handle serialization.
        
        Returns:
            Dict[str, Any]: Dictionary containing all serializable object attributes
        """
        try:
            # Get base serializable data
            data = await self.to_dict()
            return data
        except Exception as e:
            logger.error(f"Error getting data for {self.id}: {str(e)}")
            return {}
    
    async def get_basic_data(self) -> Dict[str, Any]:
        """
        Get basic data attributes on this object.
        
        Returns:
            Dict[str, Any]: Dictionary containing basic object information
        """
        try:
            result = {
                "_id": self.id,
                "type": self.type,
                "sub_type": self.sub_type,
                "state": self.state,    
                "uri": self.uri,
            }
            return result
        except Exception as e:
            logger.error(f"Error getting basic data for {self.id}: {str(e)}")
            return {}

    async def get_live_db_data(self) -> Dict[str, Any]:
        """
        Get data attributes for Parse.
        
        Returns:
            Dict[str, Any]: Dictionary containing Parse-specific data
        """
        try:
            actions = await self.get_actions()
            result = {
                "id": self.id,
                "type": self.type,
                "description": self.description,
                "sub_type": self.sub_type,
                "state": str(self.state),    
                "uri": self.uri,
                "img": self.img,
                "actions": actions,
                "state_indicators": self.state_indicators,
                "last_update": str(getattr(self, 'last_update', datetime.datetime.now())),
                "html": self.html,
            }
            
            return result
        except Exception as e:
            logger.error(f"Error getting parse data for {self.id}: {str(e)}")
            return {}
    
    def get_parse_data(self) -> Dict[str, Any]:
        """Get basic data attributes for database storage (sync version)."""
        try:
            return {
                "_id": self.id,
                "type": self.type,
                "sub_type": self.sub_type,
                "description": self.description,
                "state": self.state,
                "uri": self.uri,
            }
        except Exception as e:
            logger.error(f"Error getting parse data for {self.id}: {str(e)}")
            return {}

    async def get(self, attr: str) -> Any:
        """
        Get an attribute value from this object.
        
        Args:
            attr: Name of the attribute to get
            
        Returns:
            Any: The attribute value, or None if not found
        """ 
        try:
            if hasattr(self, attr):
                return getattr(self, attr)
            else:
                logger.warning(f"Attribute '{attr}' not found in {self.id}")
                return None
        except Exception as e:
            logger.error(f"Error getting attribute '{attr}' from {self.id}: {str(e)}")
            return None

    async def set_data(self, data: Optional[Dict[str, Any]] = None) -> bool:
        """
        Set data attributes on this object.
        
        Args:
            data: Dictionary of attribute names and values to set
            
        Returns:
            bool: True if data was set successfully, False otherwise
        """
        try:
            if data is None:
                logger.warning(f"No data provided to set_data for {self.id}")
                return False
                
            # Set each provided attribute
            for key, value in data.items():
                if hasattr(self, key):
                    setattr(self, key, value)
                else:
                    logger.warning(f"Ignoring unknown attribute '{key}' in set_data for {self.id}")
            
            # Update object state after setting data
            result = await self.update()
            return result == StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Error in set_data for {self.id}: {str(e)}")
            return False

    async def save_to_db(self, collection_name: Optional[str] = None, 
                        data: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """
        Save this object to MongoDB database.
        
        Args:
            collection_name: Name of the collection to save to (defaults to object type)
            data: Custom data to save (defaults to get_data())
            
        Returns:
            Optional[str]: Document ID if successful, None if failed
        """
        try:
            # Check if MongoDB gateway is available
            if not self.app or not hasattr(self.app, '_db') or not self.app._db:
                logger.error(f"Cannot save {self.id} to database: DataBase not available")
                return None
            
            # Check if MongoDB is connected
            if not self.app._db.is_connected():
                await self.app._db.connect()
            
            # Use default collection name if not provided
            if collection_name is None:
                collection_name = self.type
            
            # Use default data if not provided
            if data is None:
                data = await self.get_data()
            
            # Add MongoDB-specific fields
            db_data = data.copy()
            db_data.update({
                "scenario_id": self.id,
                "scenario_type": self.type,
                "scenario_sub_type": self.sub_type,
                "scenario_uri": self.uri,
                "saved_at": datetime.datetime.now().isoformat()
            })
            
            # Try to find existing document first
            existing_doc = await self.app._db.find_one(
                collection_name, 
                {"scenario_id": self.id}
            )
            
            if existing_doc:
                # Update existing document
                success = await self.app._db.update_one(
                    collection_name,
                    {"scenario_id": self.id},
                    {"$set": db_data}
                )
                if success:
                    logger.info(f"Updated {self.id} in DB collection '{collection_name}'")
                    return existing_doc.get("_id")
                else:
                    logger.error(f"Failed to update {self.id} in DB")
                    return None
            else:
                # Insert new document
                doc_id = await self.app._db.insert_one(collection_name, db_data)
                if doc_id:
                    logger.info(f"Saved {self.id} to MongoDB collection '{collection_name}' with ID {doc_id}")
                    return doc_id
                else:
                    logger.error(f"Failed to save {self.id} to MongoDB")
                    return None
                    
        except Exception as e:
            logger.error(f"Error saving {self.id} to database: {str(e)}")
            return None

    async def remove_from_db(self, collection_name: Optional[str] = None) -> bool:
        """
        Remove this object from MongoDB database.
        
        Args:
            collection_name: Name of the collection to remove from (defaults to object type)
            
        Returns:
            bool: True if successfully removed, False otherwise
        """
        try:
            # Check if MongoDB gateway is available
            if not self.app or not hasattr(self.app, '_mongodb') or not self.app._mongodb:
                logger.error(f"Cannot remove {self.id} from database: MongoDB gateway not available")
                return False
            
            # Check if MongoDB is connected
            if not self.app._mongodb.is_connected():
                logger.error(f"Cannot remove {self.id} from database: MongoDB not connected")
                return False
            
            # Use default collection name if not provided
            if collection_name is None:
                collection_name = self.type
            
            # Remove document by scenario_id
            success = await self.app._mongodb.delete_one(
                collection_name,
                {"scenario_id": self.id}
            )
            
            if success:
                logger.info(f"Removed {self.id} from MongoDB collection '{collection_name}'")
                return True
            else:
                logger.warning(f"No document found for {self.id} in MongoDB collection '{collection_name}'")
                return False
                
        except Exception as e:
            logger.error(f"Error removing {self.id} from database: {str(e)}")
            return False

    async def get_uri(self, app=None) -> Optional[str]:
        """
        Set the URI for this object using app server information.
        
        Args:
            app: Optional application reference to get server port
            
        Returns:
            Optional[str]: The URI if successfully set, None on error
        """
        try:
            if app is None:
                app = self.app

            if self.uri is None:
                if app is None:
                    logger.warning(f"Cannot set URI for {self.id}: no application provided")
                    self.uri = None
                elif app.endpoint is not None:
                    self.uri = f"{self.id}@{app.endpoint}"
                    self.ip = app.ip
                    self.port = app.port
                    self.endpoint = app.endpoint
                else:
                    logger.error(f"Cannot set URI for {self.id}: no endpoint provided")
                    self.uri = None
                
            return self.uri
                
        except Exception as e:
            logger.error(f"Error setting URI for {self.id}: {str(e)}")
            return None

    async def update(self) -> int:
        """
        Update the object's state and broadcast changes.
        
        Updates the last_update timestamp, sets URI if needed, and broadcasts 
        state changes via Parse if available.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Set URI if not already set
            if self.uri is None:
                if await self.get_uri(app=self.app) is None:
                    return StatusCode.FAILURE
            
            # Update timestamp
            self.last_update = datetime.datetime.now()
            # Real time database update
            if self._update_real_db and self.app is not None:
                live_db = await self.app.get_live_db_gateway()
                if live_db is not None:
                    data = await self.get_live_db_data()
                    await live_db.update_live_db_data(data=data)
                
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to update {self.id}: {str(e)}")
            return StatusCode.FAILURE
    # -----------Data Management-----------


    # -----------String Representation-----------
    def __str__(self) -> str:
        """
        Get a string representation of this object.
        
        Returns:
            str: String representation
        """
        try:
            # Try to get the event loop, but be defensive about it
            try:
                loop = asyncio.get_event_loop()
                # Check if the loop is both available and not closed
                if loop.is_closed():
                    # Loop is closed, use simple representation
                    return f"{self.__class__.__name__}(id='{self.id}', type='{self.type}')"
                elif loop.is_running():
                    # If we're already in an async context, we can't await
                    # Return a simpler representation
                    return f"{self.__class__.__name__}(id='{self.id}', type='{self.type}')"
                else:
                    # If we're not in an async context and loop is open, we can run the coroutine
                    data = loop.run_until_complete(self.to_dict())
                    return str(data)
            except RuntimeError:
                # No event loop in current thread or other runtime issues
                return f"{self.__class__.__name__}(id='{self.id}', type='{self.type}')"
        except Exception as e:
            logger.error(f"Error in __str__ for {self.id}: {str(e)}")
            return f"{self.__class__.__name__}(id='{self.id}', type='{self.type}')"
    
    def __repr__(self) -> str:
        """
        Get a detailed string representation of this object.
        
        Returns:
            str: Detailed string representation
        """
        return f"{self.__class__.__name__}(id='{self.id}', type='{self.type}', " \
               f"sub_type='{self.sub_type}', state='{self.state}')" 
    # -----------String Representation-----------

    async def get_public_methods(self) -> List[Dict[str, str]]:
        """
        Get a list of all public methods in this class with their descriptions.
        
        Returns:
            List[Dict[str, str]]: List of dictionaries containing method information:
                - name: Method name
                - description: Complete method description from docstring
                - is_async: Whether the method is async
        """
        try:
            methods = []
            for name, method in inspect.getmembers(self.__class__, predicate=inspect.isfunction):
                # Skip private methods (those starting with _)
                if not name.startswith('_'):
                    # Get the method's complete docstring
                    doc = method.__doc__ or ""
                    # Use the complete docstring as description
                    description = doc.strip() if doc else ""
                    methods.append({
                        "name": name,
                        "description": description,
                        "is_async": asyncio.iscoroutinefunction(method)
                    })
            return methods
        except Exception as e:
            logger.error(f"Error getting public methods for {self.id}: {str(e)}")
            return []
