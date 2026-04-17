import json
import asyncio
import inspect
from typing import Optional, Any, Dict, List, Callable
from functools import wraps
from fastapi import Request, HTTPException, Body
from interfaces.basic_interface import BasicInterface
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger


logger = setup_logger(__name__)


class RestApiInterface(BasicInterface):
    """
    Base class for REST API endpoint interfaces.
    Each endpoint method should be decorated with @RestApiInterface.endpoint to define its HTTP method and path.
    Multiple endpoints can be defined in a single interface class.
    """
    
    def __init__(self, _id: Optional[str] = None, app=None, middleware: Optional[Any] = None, 
                 description: Optional[str] = None, interface_name: Optional[str] = None, **kwargs):
        super().__init__(_id=_id, app=app, middleware=middleware, description=description, 
                         interface_name=interface_name, **kwargs)
    
    @staticmethod
    def endpoint(method: str, path: str, tags: Optional[List[str]] = None, description: Optional[str] = None):
        """
        Decorator to mark a method as a REST API endpoint.
        
        Args:
            method: HTTP method (GET, POST, PUT, DELETE, etc.)
            path: URL path for the endpoint
            tags: Optional tags for OpenAPI documentation
            description: Optional description for the endpoint
            
        Usage:
            @RestApiInterface.endpoint(method="GET", path="/health")
            async def health_check(self):
                return {"status": "ok"}
                
            @RestApiInterface.endpoint(method="POST", path="/{object_id}/execute/{method_name}")
            async def execute_method(self, object_id: str, method_name: str, **kwargs):
                # implementation
        """
        def decorator(func: Callable):
            # Store endpoint metadata on the function
            func._endpoint_method = method.upper()
            func._endpoint_path = path
            func._endpoint_tags = tags or []
            func._endpoint_description = description
            func._is_endpoint = True
            return func
        return decorator
        
    async def register_endpoint(self):
        """
        Register all endpoints found in this interface class.
        Scans for methods decorated with @RestApiInterface.endpoint and registers them.
        """
        try:
            if self.middleware is None:
                logger.error("No middleware available for endpoint registration")
                return StatusCode.FAILURE
            
            # Find all endpoint methods in this class
            endpoint_methods = self._discover_endpoints()
            
            if not endpoint_methods:
                logger.warning(f"No @RestApiInterface.endpoint decorated methods found in {self.__class__.__name__}")
                return StatusCode.SUCCESS
            
            # Register each endpoint
            for method_name, method_func, metadata in endpoint_methods:
                wrapper = self._create_wrapper_for_method(method_func, metadata)
                
                await self.middleware.register_endpoint(
                    method=metadata['method'], 
                    path=metadata['path'], 
                    handler=wrapper, 
                    tags=metadata.get('tags', []),
                    description=metadata.get('description')
                )
                
                logger.info(f"Registered endpoint: {metadata['method']} {metadata['path']} -> {method_name}")
            
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Error registering endpoints: {e}")
            return StatusCode.FAILURE
    
    def _discover_endpoints(self) -> List[tuple]:
        """
        Discover all methods decorated with @RestApiInterface.endpoint in this class.
        
        Returns:
            List of tuples: (method_name, method_function, metadata_dict)
        """
        endpoints = []
        
        # Inspect all methods in this class
        for method_name in dir(self):
            if method_name.startswith('_'):
                continue
                
            method_func = getattr(self, method_name)
            
            # Check if it's a callable method with endpoint decoration
            if (callable(method_func) and 
                hasattr(method_func, '_is_endpoint') and 
                method_func._is_endpoint):
                
                metadata = {
                    'method': method_func._endpoint_method,
                    'path': method_func._endpoint_path,
                    'tags': getattr(method_func, '_endpoint_tags', []),
                    'description': getattr(method_func, '_endpoint_description', None)
                }
                
                endpoints.append((method_name, method_func, metadata))
        
        return endpoints
    
    def _create_wrapper_for_method(self, method_func: Callable, metadata: Dict[str, Any]) -> Callable:
        """
        Create a FastAPI-compatible wrapper for the given endpoint method.
        Automatically handles parameter injection based on method signature.
        """
        # Get method signature
        sig = inspect.signature(method_func)
        
        # Extract parameters (excluding 'self')
        params = []
        has_var_keyword = False
        for param_name, param in sig.parameters.items():
            if param_name != 'self':
                params.append((param_name, param.annotation, param.default))
                if param.kind == inspect.Parameter.VAR_KEYWORD:
                    has_var_keyword = True
        
        method_name = method_func.__name__
        
        # Create wrapper based on signature patterns
        if not params:
            # No parameters
            async def endpoint_wrapper():
                return await method_func()
                
        elif len(params) == 1:
            param_name = params[0][0]
            param_annotation = params[0][1] if params[0][1] != inspect.Parameter.empty else str
            
            if param_name == 'object_id':
                # Single object_id parameter
                async def endpoint_wrapper(object_id: str):
                    return await method_func(object_id=object_id)
            else:
                # Single generic parameter - create wrapper with correct parameter name
                # We need to dynamically create a function with the correct parameter name
                exec_globals = {'method_func': method_func, 'param_name': param_name, 'param_annotation': param_annotation}
                wrapper_code = f"""
async def endpoint_wrapper({param_name}: param_annotation):
    return await method_func({param_name}={param_name})
"""
                exec(wrapper_code, exec_globals)
                endpoint_wrapper = exec_globals['endpoint_wrapper']
                # Fix the annotation
                endpoint_wrapper.__annotations__[param_name] = param_annotation
                    
        elif (len(params) >= 2 and params[0][0] == 'object_id' and params[1][0] == 'method_name') or has_var_keyword:
            # Special case: object_id + method_name (with or without **kwargs)
            async def endpoint_wrapper(object_id: str, method_name: str, request: Request):
                try:
                    body_data = await request.json()
                except Exception:
                    body_data = {}
                return await method_func(object_id=object_id, method_name=method_name, **body_data)
                
        elif any(param[0] == 'kwargs' or (param[2] != inspect.Parameter.empty and param[0] not in ['object_id', 'method_name']) for param in params):
            # Method has **kwargs or default parameters - likely accepts request body
            path_params = [p[0] for p in params if p[0] in ['object_id', 'method_name', 'user_id', 'item_id']]
            
            if path_params:
                # Has path parameters + body
                if len(path_params) == 1:
                    async def endpoint_wrapper(path_param: str, request: Request):
                        try:
                            body_data = await request.json()
                        except Exception:
                            body_data = {}
                        kwargs = {path_params[0]: path_param}
                        kwargs.update(body_data)
                        return await method_func(**kwargs)
                elif len(path_params) == 2:
                    async def endpoint_wrapper(path_param1: str, path_param2: str, request: Request):
                        try:
                            body_data = await request.json()
                        except Exception:
                            body_data = {}
                        kwargs = {path_params[0]: path_param1, path_params[1]: path_param2}
                        kwargs.update(body_data)
                        return await method_func(**kwargs)
                else:
                    # Generic fallback for multiple path params
                    async def endpoint_wrapper(*args, **kwargs):
                        return await method_func(*args, **kwargs)
            else:
                # Body only
                async def endpoint_wrapper(request: Request):
                    try:
                        body_data = await request.json()
                    except Exception:
                        body_data = {}
                    return await method_func(**body_data)
        else:
            # Generic case - map parameters directly with correct names
            param_names = [p[0] for p in params]
            param_annotations = {p[0]: (p[1] if p[1] != inspect.Parameter.empty else str) for p in params}
            
            # Create wrapper with dynamically named parameters
            param_list = ', '.join(f"{name}: str" for name in param_names)  # Use str for simplicity
            call_args = ', '.join(f"{name}={name}" for name in param_names)
            
            exec_globals = {'method_func': method_func}
            wrapper_code = f"""
async def endpoint_wrapper({param_list}):
    return await method_func({call_args})
"""
            exec(wrapper_code, exec_globals)
            endpoint_wrapper = exec_globals['endpoint_wrapper']
            # Fix annotations
            for name, annotation in param_annotations.items():
                endpoint_wrapper.__annotations__[name] = annotation
        
        # Set a unique name for the wrapper to avoid FastAPI operation ID conflicts
        endpoint_wrapper.__name__ = f"{method_name}_wrapper_{metadata['method'].lower()}_{metadata['path'].replace('/', '_').replace('{', '').replace('}', '')}"
        
        return endpoint_wrapper

    async def unregister_endpoint(self, method: str, path: str) -> int:
        """
        Unregister an endpoint.
        """
        if self.middleware is not None:
            await self.middleware.unregister_endpoint(method=method, path=path)
            
        return StatusCode.SUCCESS
            
    async def unregister_all_endpoints(self) -> int:
        """
        Unregister all endpoints.
        """
        endpoint_methods = self._discover_endpoints()
        if not endpoint_methods:
            logger.warning(f"No @RestApiInterface.endpoint decorated methods found in {self.__class__.__name__}")
            return StatusCode.SUCCESS
        
        # Register each endpoint
        for method_name, method_func, metadata in endpoint_methods:
            await self.unregister_endpoint(method=metadata['method'], path=metadata['path'])
            logger.info(f"Unregistered endpoint: {metadata['method']} {metadata['path']} -> {method_name}")
            
        return StatusCode.SUCCESS

class HealthCheckInterface(RestApiInterface):
    """
    Health check interface with multiple endpoints.
    """
    def __init__(self, _id: Optional[str] = None, app=None, middleware: Optional[Any] = None, 
                 description: Optional[str] = None, interface_name: Optional[str] = None, **kwargs):
        super().__init__(_id=_id, app=app, middleware=middleware, description=description, 
                         interface_name=interface_name, **kwargs)
        
    @RestApiInterface.endpoint(method="GET", path="/health", description="Basic health check")
    async def health_check(self) -> Any:
        """Health check endpoint."""
        return {"status": "ok"}
    
    @RestApiInterface.endpoint(method="GET", path="/status", description="Detailed status check")
    async def status_check(self) -> Any:
        """Detailed status endpoint."""
        return {
            "status": "ok", 
            "timestamp": str(asyncio.get_event_loop().time()),
            "app_id": self.app.id if self.app else None
        }

class GetMethodsInterface(RestApiInterface):
    """
    Get methods interface.
    """
    def __init__(self, _id: Optional[str] = None, app=None, middleware: Optional[Any] = None, 
                 description: Optional[str] = None, interface_name: Optional[str] = None, **kwargs):
        super().__init__(_id=_id, app=app, middleware=middleware, description=description, 
                         interface_name=interface_name, **kwargs)
        
    @RestApiInterface.endpoint(method="GET", path="/{object_id}/get-methods", description="Get public methods for an object")
    async def get_object_methods(self, object_id: str) -> Any:
        """Get a list of all public methods available for a given object."""
        if not hasattr(self, "app") or self.app is None:
            raise HTTPException(status_code=404, detail="No application context available")
            
        # Try to find object in app's objects
        obj = await self.app.get_object(object_id)
        if obj is None:
            raise HTTPException(status_code=404, detail=f"Object with ID {object_id} not found")
            
        # Get and return the public methods
        return await obj.get_public_methods()

class ExecuteMethodInterface(RestApiInterface):
    """
    Execute method interface.
    """
    def __init__(self, _id: Optional[str] = None, app=None, middleware: Optional[Any] = None, 
                 description: Optional[str] = None, interface_name: Optional[str] = None, **kwargs):
        super().__init__(_id=_id, app=app, middleware=middleware, description=description, 
                         interface_name=interface_name, **kwargs)
    
    @RestApiInterface.endpoint(method="POST", path="/{object_id}/execute/{method_name}", description="Execute a method on an object")
    async def execute_object_method(self, object_id: str, method_name: str, **kwargs) -> Any:
        """Execute a public method on a given object."""
        try:
            logger.debug(f"Executing {method_name} on {object_id} with params: {kwargs}")
            
            if not hasattr(self, "app") or self.app is None:
                raise HTTPException(status_code=404, detail="No application context available")
                
            # Extract object type from params and remove it so it's not passed to the method
            params = dict(kwargs)
            obj_type = params.pop("type", None) if params else None
            
            logger.debug(f"Looking for object {object_id} of type {obj_type}")
            
            # Try to find object in app's objects
            obj = await self.app.get_object(object_id)
            if obj is None:
                raise HTTPException(status_code=404, detail=f"Object with ID {object_id} not found")
            
            logger.debug(f"Found object: {obj}")
            
            # Check if method exists and is public
            if not hasattr(obj, method_name) or method_name.startswith('_'):
                raise HTTPException(status_code=404, detail=f"Method {method_name} not found or not public")
            
            method = getattr(obj, method_name)
            logger.debug(f"Found method: {method}")
            
            # Check if method is a coroutine (async method)
            is_coroutine = inspect.iscoroutinefunction(method)
            logger.debug(f"Method is coroutine: {is_coroutine}")
            
            # Execute method with or without parameters
            if params:
                logger.debug(f"Calling method with params: {params}")
                if is_coroutine:
                    result = await method(**params)
                else:
                    result = method(**params)
            else:
                logger.debug(f"Calling method without params")
                if is_coroutine:
                    result = await method()
                else:
                    result = method()
                
            logger.debug(f"Method result: {result}")
            logger.debug(f"Result type: {type(result)}")
            
            return {"result": result}
            
        except HTTPException:
            # Re-raise HTTP exceptions
            raise
        except Exception as e:
            logger.error(f"Exception in execute_method: {str(e)}")
            logger.error(f"Exception type: {type(e)}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Error executing method: {str(e)}")
        
        
class TestInterface(RestApiInterface):
    """
    Test interface.
    """
    def __init__(self, _id: Optional[str] = None, app=None, middleware: Optional[Any] = None, 
                 description: Optional[str] = None, interface_name: Optional[str] = None, **kwargs):
        super().__init__(_id=_id, app=app, middleware=middleware, description=description, 
                         interface_name=interface_name, **kwargs)
        
    @RestApiInterface.endpoint(method="GET", path="/test/{anything}", description="Test endpoint")
    async def test(self, anything: str) -> Any:
        """Test endpoint."""
        return {"status": "ok", "anything": anything}