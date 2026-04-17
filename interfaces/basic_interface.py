"""
Architectural Rules for REST API Interfaces and Middleware

1. Interfaces and Middleware must be on the same app (same endpoint).
   - When an interface is created, it must be associated with the same app instance as its parent middleware.
   - The interface and middleware must share the same endpoint (host/port).

2. Interfaces must be created by Middleware via a method called create_interface.
   - Middleware is responsible for instantiating and registering interfaces.
   - Interfaces should not be instantiated directly by user code; always use Middleware.create_interface().

3. Interfaces can notify other Middleware or Components.
   - Interfaces should provide a notify method to send notifications to other middleware or components in the app.
   - This enables decoupled communication between interfaces, middleware, and components.
"""

from __future__ import unicode_literals
from utils.scenario_basic import ScenarioBasic
import datetime, logging
from utils.scenario_object import ScenarioObject
from typing import Optional, Any
from utils.features.status_codes import StatusCode

logger = logging.getLogger(__name__)

class BasicInterface(ScenarioBasic):
    instances = []

    def __init__(self, _id: Optional[str] = None, description: Optional[str] = None, app: Optional[Any] = None, 
                 middleware: Optional[Any] = None, interface_name: Optional[str] = None):
        """
        Initialize a basic interface.

        Inherits from ScenarioBasic to integrate with the scenario framework.
        Sets up interface attributes and initializes middleware connection if provided.

        Args:
            _id (Optional[str]): Unique identifier for this interface
            description (Optional[str]): Description of this interface
            app (Optional[Any]): Reference to the parent application
            middleware (Optional[Any]): Reference to the middleware object
            interface_name (Optional[str]): Name of this interface instance

        Attributes:
            active (bool): Whether interface is active
            busy (bool): Whether interface is currently busy
            middleware (Any): Reference to middleware object
            type (str): Object type, set to "interface"
            sub_type (str): Interface subtype, set to "basic_interface"
            html (str): HTML template file
            img (str): Image file for interface
            interface_name (str): Name of this interface

        Raises:
            Exception: If initialization fails, logs error
        """
        try:
            self.active = True
            self.busy = False
            self.middleware = middleware
            
            html = "basic_interface.html"
            img = "digital_wave.png"

            self.interface_name = interface_name
            
            ScenarioBasic.__init__(self, init_function=self._init, type="interface", sub_type="basic_interface", 
                                   _id=_id, app=app, description=description, html=html, img=img)
            
            if self.app is not None:
                self.app._add_object(obj=self, obj_type="interface")
            
        except Exception as e:
            logger.error(str(e))
            
    async def _init(self):
        try:
            self.init_completed = True
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(self.id) + ": " + str(e))
            self.init_completed = False
            return StatusCode.FAILURE
        
    async def handle(self) -> int:
        """
        Handle interface operations. Extends BasicComponent's handle method.

        Returns:
            int: Status code indicating success or failure
        """
        try:
            # Interface-specific handling logic can be added here
            
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Error in {self.__class__.__name__}.handle(): {str(e)}")
            return StatusCode.FAILURE
        
        
    async def destroy(self):
        try:
            # Remove from app's object container if it was added there
            if self.app is not None:
                await self.app.remove_object(_id=self.id, obj_type="interface")
            
            await super().destroy()
            if self in self.instances:
                self.instances.remove(self)
        except Exception as e:
            logger.error(str(e))
            # Don't call destroy recursively - just log the error

    
