from utils.scenario_basic import ScenarioBasic
from utils.features.logger import setup_logger
from utils.features.status_codes import StatusCode
from typing import Dict, Any
logger = setup_logger(__name__)

class BasicComponent(ScenarioBasic):
    """Base class for components with interface management and state tracking."""

    instances = []

    def __init__(self, app=None, _id:str=None, description:str=None, title:str=None, interfaces:dict=None, update_real_db:bool=True):
        """Initialize a basic component.
        
        Args:
            app: Parent application instance
            _id: Unique identifier
            description: Component description
            title: Display title
            interfaces: Dict of interface objects
        """
        try:
            self.title = title
            self.active = True
            self.busy = False
            self.used = False

            self._interfaces_initiated = False
            self._interfaces = interfaces or {}
            if hasattr(self, "_interfaces"):
                self._interfaces.update(interfaces or {})

            super().__init__(init_function=self._init, id=_id, description=description, 
                           app=app, type="component", html="basic_component.html",
                           img="scenario_logo.svg", update_real_db=update_real_db)

            # Add to app asynchronously if app is available
            if self.app is not None:
                self.app._add_object(obj=self, obj_type="component")
                    
        except Exception as e:
            logger.error(f"Failed to initialize {self.__class__.__name__}: {str(e)}")

    async def _setup_state_indicators(self):
        """Set up the component's state indicators asynchronously."""
        indicators = [
            ("state", "state", self.state),
            ("active", "active", self.active),
            ("used", "used", self.used)
        ]
        for _id, title, value in indicators:
            await self.add_state_indicator(_id=_id, title=title, value=value)

    async def _init(self) -> int:
        """Initialize interfaces and register notification receivers."""
        try:
            for interface in self._interfaces.values():
                if await interface.subscribe(obj_uri= await self.get_uri()) != StatusCode.SUCCESS:
                    return StatusCode.FAILURE

            self._interfaces_initiated = True
            
            # Add state indicators asynchronously
            await self._setup_state_indicators()
            await self.add_action(method=self.restore, title="restore", 
                          description="Restore component to initial state")
            
            await self.update()
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"{self.id}: Failed to initialize interfaces: {str(e)}")
            self._interfaces_initiated = False
            return StatusCode.FAILURE

    async def update(self) -> int:
        """Update component state indicators."""
        try:
            await self.update_state_indicator(_id="state", value=self.state)
            await self.update_state_indicator(_id="active", value=self.active)
            await self.update_state_indicator(_id="used", value=self.used)
            return await super().update()
        except Exception as e:
            logger.error(f"Failed to update {self.id}: {str(e)}")
            return StatusCode.FAILURE
        
    async def get_live_db_data(self) -> Dict[str, Any]:
        """Get data attributes for Parse."""
        result = await super().get_live_db_data()
        result["title"] = self.title
        result["used"] = self.used
        result["busy"] = self.busy
        result["active"] = self.active
        
        return result

    async def activate(self) -> int:
        """Activate the component."""
        try:
            self.active = True
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to activate {self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def deactivate(self) -> int:
        """Deactivate the component."""
        try:
            self.active = False
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to deactivate {self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def restore(self) -> int:
        """Restore component to initial state."""
        try:
            logger.info(f"Restoring component: {self.id}")
            self.state = "restored"
            self.used = False
            await self.update()
            # Use app's _create_task method
            if self.app and hasattr(self.app, '_create_task'):
                self.app._create_task(self.notify(subject="confirm restore"), return_result=False)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: Failed to restore component: {str(e)}")
            return StatusCode.FAILURE