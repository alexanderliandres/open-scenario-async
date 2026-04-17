from typing import Optional, Dict, Any
from utils.scenario_basic import ScenarioBasic
from utils.features.logger import setup_logger
from utils.features.status_codes import StatusCode

logger = setup_logger(__name__)



class BasicElement(ScenarioBasic):
    """Base class for scenario elements with component management and state tracking."""
    
    instances = []

    def __init__(self, app=None, _id=None, description=None, title=None,
                 components: Dict = None, applications: Dict = None, sub_type: str = "basic_element",
                 update_real_db: bool = True, img: str = "basic_element.png",
                 html: str = "basic_element.html", **kwargs):
        """Initialize a basic element.

        Args:
            app: Parent application instance
            _id: Unique identifier
            description: Element description
            title: Display title
            components: Dict of component objects
            applications: Dict of application objects
            img: Image filename
            html: HTML template filename
        """
        try:
            self.title = title
            self.active = True
            self.busy = False
            self.used = False
            self.lang = "en"

            self._components_initiated = False
            self._components = components or {}
            self._applications = applications or {}

            super().__init__(init_function=self._init, _id=_id, description=description, app=app,
                             type="element", sub_type=sub_type, html=html, img=img,
                             update_real_db=update_real_db)

            if app is not None:
                self.app._add_object(obj=self, obj_type="element")

        except Exception as e:
            logger.error(f"Failed to initialize {self.__class__.__name__}: {str(e)}")

    async def _setup_state_indicators(self):
        """Set up the element's state indicators asynchronously."""
        indicators = [
            ("state", "state", self.state),
            ("active", "active", self.active), 
            ("used", "used", self.used)
        ]
        for _id, title, value in indicators:
            # Update existing indicator or add new one if it doesn't exist
            if _id in self.state_indicators:
                await self.update_state_indicator(_id=_id, value=value)
            else:
                await self.add_state_indicator(_id=_id, title=title, value=value)
            
    async def get_live_db_data(self) -> Dict[str, Any]:
        """Get data attributes for Parse."""
        result = await super().get_live_db_data()

        result["title"] = self.title
        result["used"] = self.used
        result["busy"] = self.busy
        result["active"] = self.active
        result["lang"] = self.lang
        result["init_result"] = self._init_result

        return result

    async def update_component(self, component_id: str, value: Any):
        """Update a component."""
        self._components[component_id] = value
        value.subscribe(obj_uri=self.get_uri())
        
    async def update_application(self, application_id: str, value: Any):
        """Update an application."""
        self._applications[application_id] = value
        value.subscribe(obj_uri=self.get_uri())
        
    async def _init(self) -> int:
        """Initialize components and register notification receivers."""
        try:
            if not await self.is_initiated():
                # Initialize components
                for objects in [self._components, self._applications]:
                    if not await self._init_objects(objects):
                        return StatusCode.FAILURE

            # Add state indicators asynchronously
            await self._setup_state_indicators()
            await self.add_action(method=self.restore, title="Restore", description="Restore element to initial state", color="orange")
            await self.add_action(method=self.activate, title="Activate", description="Activate element", color="positive")
            await self.add_action(method=self.deactivate, title="Deactivate", description="Deactivate element", color="grey")

            self._components_initiated = True
            await self.update()
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            self._components_initiated = False
            return StatusCode.FAILURE

    async def _init_objects(self, objects: Dict) -> bool:
        """Initialize a dictionary of objects with notification receivers.
        
        Args:
            objects: Dictionary of objects to initialize
            
        Returns:
            bool: True if successful, False if any initialization failed
        """
        for value in objects.values():
            if value is not None:
                if await value.subscribe(obj_uri=await self.get_uri()) != StatusCode.SUCCESS:
                    return False
        return True

    async def is_initiated(self) -> bool:
        """Check if element is fully initialized."""
        return bool(self._components_initiated and await super().is_initiated())

    async def update(self) -> int:
        """Update element state indicators."""
        try:
            await self._setup_state_indicators()
            return await super().update()
        except Exception as e:
            logger.error(f"Failed to update {self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def set_lang(self, lang: Optional[str] = None) -> int:
        """Set element language."""
        try:
            self.lang = lang
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to set language for {self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def activate(self) -> int:
        """Activate the element."""
        try:
            self.active = True
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to activate {self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def deactivate(self) -> int:
        """Deactivate the element."""
        try:
            self.active = False
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to deactivate {self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def is_active(self) -> bool:
        """Check if element is active."""
        return self.active

    #@ScenarioBasic.register_action(title="restore", description="restore element")
    async def restore(self) -> int:
        """Restore element to initial state."""
        try:
            if not self.is_initiated():
                return StatusCode.FAILURE
                
            logger.info(f"Restoring: {self.id}")
            
            self.state = "restored"
            self.used = False
            await self.update()
            await self.notify(subject="confirm restore")
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"{self.id}: element could not be restored: {str(e)}")
            return StatusCode.FAILURE