from typing import Optional, Dict, Any, Callable, List
from threading import Thread, Event
from fastapi import FastAPI, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
import uvicorn, asyncio, inspect
from .basic_middleware import BasicMiddleware
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger

logger = setup_logger(__name__)


class RestApiServer(BasicMiddleware, Thread):
    """
    A REST API server that inherits from both BasicMiddleware and Thread.
    Uses FastAPI to provide HTTP endpoints.
    """
    
    def __init__(self, app=None, _id: str = "rest_api_server", host: str = "0.0.0.0", port: int = 8000, 
                 description: str = None, interfaces: dict = None, **kwargs):
        """
        Initialize the REST API server.
        
        Args:
            app: Parent application instance
            _id: Unique identifier for the server
            host: The host to bind the server to
            port: The port to bind the server to
            **kwargs: Additional arguments passed to BasicElement
        """
        # Initialize Thread first
        Thread.__init__(self, daemon=True)
        
        # Initialize BasicMiddleware
        BasicMiddleware.__init__(self, description=description or "Dynamic REST API for Scenario Framework", 
                                 _id=_id, app=app, interfaces=interfaces)
        
        # Server configuration
        self.host = host
        self.host_port = port
        self.host_ip = self.app.ip if host == "0.0.0.0" else host
        
        # Create FastAPI app with custom OpenAPI info
        self.fast_api_app = FastAPI(
            title="Scenario REST API",
            description="Dynamic REST API for Scenario Framework",
            version="1.0.0",
            docs_url="/docs",
            redoc_url="/redoc",
            openapi_url="/openapi.json"
        )
        
        # Configure CORS
        self.fast_api_app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
        
        # Track registered endpoints
        self._registered_endpoints: List[Dict[str, Any]] = []
        
        # Server state
        self._server_running = Event()
        self._config = None
    
    async def _init(self):
        """Initialize the REST API server."""
        result = await super()._init()
        if result == StatusCode.SUCCESS:
            for interface in self._interfaces.values():
                await interface.register_endpoint()
        return result
           
    async def update_interface(self, interface_id: str, value: Any):
        """Update an interface."""
        try:
            await super().update_interface(interface_id, value)
            await value.register_endpoint()
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE
        return StatusCode.SUCCESS
        
    async def _update_api_docs(self):
        """
        Update the OpenAPI documentation with the latest endpoints.
        This is called whenever new endpoints are registered.
        """
        try:
            # Generate new OpenAPI schema
            openapi_schema = get_openapi(
                title=self.fast_api_app.title,
                version=self.fast_api_app.version,
                description=self.fast_api_app.description,
                routes=self.fast_api_app.routes,
            )
            
            # Update the app's OpenAPI schema
            self.fast_api_app.openapi_schema = openapi_schema
            
            logger.info("API documentation updated successfully")
        except Exception as e:
            logger.error(f"Failed to update API documentation: {str(e)}")
            raise

    async def _track_endpoint(self, method: str, path: str, handler: Callable, **kwargs):
        """
        Track a registered endpoint for potential server updates.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            path: The URL path for the endpoint
            handler: The async function to handle the request
            **kwargs: Additional arguments passed to the endpoint
        """
        endpoint_info = {
            "method": method,
            "path": path,
            "handler": handler,
            "kwargs": kwargs
        }
        self._registered_endpoints.append(endpoint_info)
        logger.info(f"Tracked new endpoint: {method} {path}")
        
        # Update API documentation
        await self._update_api_docs()

    async def _untrack_endpoint(self, method: str, path: str) -> bool:
        """
        Remove an endpoint from tracking.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            path: The URL path for the endpoint
            
        Returns:
            bool: True if endpoint was found and removed, False otherwise
        """
        for i, endpoint in enumerate(self._registered_endpoints):
            if endpoint["method"] == method and endpoint["path"] == path:
                self._registered_endpoints.pop(i)
                logger.info(f"Untracked endpoint: {method} {path}")
                return True
        return False

    async def _update_server(self):
        """
        Update the server configuration to include new endpoints.
        This is called when new endpoints are registered while the server is running.
        """
        if not self._server_running.is_set():
            return

        try:
            # Create new config with updated routes
            new_config = uvicorn.Config(
                self.fast_api_app,
                host=self.host,
                port=self.host_port,
                log_level="info"
            )
            
            # Update server with new config
            if self._config is not None:
                self._config = new_config
                logger.info("Server configuration updated with new endpoints")
        except Exception as e:
            logger.error(f"Failed to update server configuration: {str(e)}")
            raise

    async def register_endpoint(self, method: str, path: str, handler: Callable, **kwargs) -> bool:
        """
        Register an endpoint with the specified HTTP method.
        
        Args:
            method: HTTP method (GET, POST, PUT, DELETE, etc.)
            path: The URL path for the endpoint
            handler: The async function to handle the request
            **kwargs: Additional arguments to pass to FastAPI's endpoint decorator
            
        Returns:
            bool: True if endpoint was registered successfully
            
        Raises:
            HTTPException: If the endpoint cannot be registered
        """
        try:
            # Convert method to uppercase for consistency
            method = method.upper()
            
            # Register with FastAPI
            if method == "GET":
                self.fast_api_app.get(path, **kwargs)(handler)
            elif method == "POST":
                self.fast_api_app.post(path, **kwargs)(handler)
            elif method == "PUT":
                self.fast_api_app.put(path, **kwargs)(handler)
            elif method == "DELETE":
                self.fast_api_app.delete(path, **kwargs)(handler)
            else:
                # For custom HTTP methods
                self.fast_api_app.add_api_route(
                    path=path,
                    endpoint=handler,
                    methods=[method],
                    **kwargs
                )
            
            # Track the endpoint
            await self._track_endpoint(method, path, handler, **kwargs)
            
            # Update server configuration
            await self._update_server()
            
            logger.info(f"Registered {method} endpoint: {path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to register endpoint {method} {path}: {str(e)}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to register endpoint: {str(e)}"
            )

    async def register_get_endpoint(self, path: str, handler: Callable, **kwargs) -> bool:
        """
        Register a GET endpoint.
        
        Args:
            path: The URL path for the endpoint
            handler: The async function to handle the request
            **kwargs: Additional arguments to pass to FastAPI's get decorator
            
        Returns:
            bool: True if endpoint was registered successfully
        """
        return await self.register_endpoint("GET", path, handler, **kwargs)

    async def register_post_endpoint(self, path: str, handler: Callable, **kwargs) -> bool:
        """
        Register a POST endpoint.
        
        Args:
            path: The URL path for the endpoint
            handler: The async function to handle the request
            **kwargs: Additional arguments to pass to FastAPI's post decorator
            
        Returns:
            bool: True if endpoint was registered successfully
        """
        return await self.register_endpoint("POST", path, handler, **kwargs)

    async def register_put_endpoint(self, path: str, handler: Callable, **kwargs) -> bool:
        """
        Register a PUT endpoint.
        
        Args:
            path: The URL path for the endpoint
            handler: The async function to handle the request
            **kwargs: Additional arguments to pass to FastAPI's put decorator
            
        Returns:
            bool: True if endpoint was registered successfully
        """
        return await self.register_endpoint("PUT", path, handler, **kwargs)

    async def register_delete_endpoint(self, path: str, handler: Callable, **kwargs) -> bool:
        """
        Register a DELETE endpoint.
        
        Args:
            path: The URL path for the endpoint
            handler: The async function to handle the request
            **kwargs: Additional arguments to pass to FastAPI's delete decorator
            
        Returns:
            bool: True if endpoint was registered successfully
        """
        return await self.register_endpoint("DELETE", path, handler, **kwargs)

    def run(self):
        """
        Run the FastAPI server using uvicorn.
        This method is called when the thread starts.
        """
        try:
            self._server_running.set()
            self._config = uvicorn.Config(
                self.fast_api_app,
                host=self.host,
                port=self.host_port,
                log_level="info"
            )
            server = uvicorn.Server(self._config)
            server.run()
        except Exception as e:
            self.state = StatusCode.FAILURE
            self._server_running.clear()
            raise e
        finally:
            self._server_running.clear()

    async def start_server(self) -> int:
        """
        Start the REST API server in a separate thread.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            self.start()  # Start the thread
            self.state = StatusCode.SUCCESS
            return StatusCode.SUCCESS
        except Exception as e:
            self.state = StatusCode.FAILURE
            return StatusCode.FAILURE
    
    async def stop_server(self) -> int:
        """
        Stop the REST API server.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            self._server_running.clear()
            self.state = StatusCode.SUCCESS
            return StatusCode.SUCCESS
        except Exception as e:
            self.state = StatusCode.FAILURE
            return StatusCode.FAILURE

    async def get_api_docs_url(self) -> str:
        """
        Get the URL for the API documentation.
        
        Returns:
            str: The URL where the API documentation can be accessed
        """
        return f"http://{self.host}:{self.host_port}/docs"

    async def get_redoc_url(self) -> str:
        """
        Get the URL for the ReDoc API documentation.
        
        Returns:
            str: The URL where the ReDoc API documentation can be accessed
        """
        return f"http://{self.host}:{self.host_port}/redoc"

    async def get_openapi_url(self) -> str:
        """
        Get the URL for the OpenAPI JSON schema.
        
        Returns:
            str: The URL where the OpenAPI JSON schema can be accessed
        """
        return f"http://{self.host}:{self.host_port}/openapi.json"

    async def get_api_url(self) -> str:
        """
        Get the URL for the API.
        
        Returns:
            str: The URL where the API can be accessed
        """
        return f"http://{self.host_ip}:{self.host_port}"

    async def unregister_endpoint(self, method: str, path: str) -> bool:
        """
        Unregister an endpoint from the server.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            path: The URL path for the endpoint
            
        Returns:
            bool: True if endpoint was found and removed, False otherwise
            
        Raises:
            HTTPException: If the endpoint cannot be unregistered
        """
        try:
            # Remove the route from FastAPI
            for route in self.fast_api_app.routes:
                if route.path == path and route.methods == {method.upper()}:
                    self.fast_api_app.routes.remove(route)
                    break
            
            # Remove from tracking
            if await self._untrack_endpoint(method, path):
                # Update API documentation
                await self._update_api_docs()
                # Update server configuration
                await self._update_server()
                return True
                
            logger.warning(f"Endpoint not found: {method} {path}")
            return False
            
        except Exception as e:
            logger.error(f"Failed to unregister endpoint {method} {path}: {str(e)}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to unregister endpoint: {str(e)}"
            )

    async def unregister_get_endpoint(self, path: str) -> bool:
        """
        Unregister a GET endpoint.
        
        Args:
            path: The URL path for the endpoint
            
        Returns:
            bool: True if endpoint was found and removed, False otherwise
        """
        return await self.unregister_endpoint("GET", path)

    async def unregister_post_endpoint(self, path: str) -> bool:
        """
        Unregister a POST endpoint.
        
        Args:
            path: The URL path for the endpoint
            
        Returns:
            bool: True if endpoint was found and removed, False otherwise
        """
        return await self.unregister_endpoint("POST", path)

    async def unregister_put_endpoint(self, path: str) -> bool:
        """
        Unregister a PUT endpoint.
        
        Args:
            path: The URL path for the endpoint
            
        Returns:
            bool: True if endpoint was found and removed, False otherwise
        """
        return await self.unregister_endpoint("PUT", path)

    async def unregister_delete_endpoint(self, path: str) -> bool:
        """
        Unregister a DELETE endpoint.
        
        Args:
            path: The URL path for the endpoint
            
        Returns:
            bool: True if endpoint was found and removed, False otherwise
        """
        return await self.unregister_endpoint("DELETE", path)

    async def get_registered_endpoints(self) -> List[Dict[str, Any]]:
        """
        Get a list of all currently registered endpoints.
        
        Returns:
            List[Dict[str, Any]]: List of registered endpoint information
        """
        return [
            {
                "method": endpoint["method"],
                "path": endpoint["path"],
                "kwargs": endpoint["kwargs"]
            }
            for endpoint in self._registered_endpoints
        ] 