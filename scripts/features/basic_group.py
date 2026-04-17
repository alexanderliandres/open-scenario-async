from utils.scenario_basic import ScenarioBasic
from utils.features.logger import setup_logger
from typing import Any, Dict, Optional
from utils.features.status_codes import StatusCode
logger = setup_logger(__name__)

class BasicGroup(ScenarioBasic):
    """A class representing a group of elements that can be shown or hidden"""

    def __init__(self, app:Optional[Any]=None, _id:Optional[str]=None, title:Optional[str]=None, 
                 description:Optional[str]=None, script:Optional[Any]=None):
        """Initialize a BasicGroup
        
        Args:
            app: Parent application instance
            _id: Group identifier 
            title: Group title
            description: Group description
            script: Parent script instance
        """
        try:
            logger.info(f"Creating group: {_id}")
            
            self.title = title

            # Store elements
            self._elements = {}
            self._hidden_elements = {}
            self._script = script

            # Track element state
            self.elements = {}
            self.elements_missing = []
            self.count = 0
            super().__init__(app=app, _id=_id, description=description, type="group",
                             sub_type="basic_group", html="group.html", img="group.png",
                             init_function=self._init)

        except Exception as e:
            logger.error(f"Failed to initialize group: {str(e)}")

    async def _init(self) -> int:
        """Initialize the group asynchronously."""
        try:
            await self.add_state_indicator(_id="count", title="Elements", value=len(self._elements))
            self.init_completed = True
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to initialize group: {str(e)}")
            return StatusCode.FAILURE

    async def add_element(self, element=None, hidden=False):
        """Add an element to the group
        
        Args:
            element: Element to add
            hidden: Whether element should be hidden
            
        Returns:
            Status code indicating success/failure
        """
        try:
            if element is None:
                return StatusCode.ERROR
                
            target = self._hidden_elements if hidden else self._elements
            target[await element.get_uri()] = element
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to add element: {str(e)}")
            return StatusCode.ERROR

    async def remove_element(self, element=None):
        """Remove an element from the group
        
        Args:
            element: Element to remove
            
        Returns:
            Status code indicating success/failure
        """
        try:
            if element is None or element.uri not in self._elements:
                return StatusCode.ERROR
                
            del self._elements[element.uri]
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to remove element: {str(e)}")
            return StatusCode.ERROR

    async def get_missing_elements(self):
        """Get list of elements with missing data
        
        Returns:
            List of elements with no data
        """
        try:
            missing = []
            for element in self._elements.values():
                if element.get_data() is None:
                    missing.append(element)
            return missing

        except Exception as e:
            logger.error(f"Failed to get missing elements: {str(e)}")
            return StatusCode.ERROR

    async def element_exists(self, element_id=None):
        """Check if element exists in group
        
        Args:
            element_id: ID of element to check
            
        Returns:
            Boolean indicating if element exists
        """
        try:
            if element_id is None:
                return False
            return (element_id in self._elements or 
                   element_id in self._hidden_elements)

        except Exception as e:
            logger.error(f"Failed to check element existence: {str(e)}")
            return StatusCode.ERROR

    async def get_live_db_data(self) -> Dict[str, Any]:
        """Get data attributes for Parse including elements list."""
        result = await super().get_live_db_data()
        result["title"] = self.title
        result["elements"] = list(self._elements.keys())
        result["count"] = len(self._elements)
        return result

    async def get_data(self):
        """Get group data including all elements
        
        Returns:
            Dictionary containing group data
        """
        try:
            self.elements = {
                element.id: element.get_data()
                for element in self._elements.values()
            }
            
            self.elements_missing = self.get_missing_elements()
            self.count = len(self._elements) - len(self.elements_missing)

            return await super().get_data()

        except Exception as e:
            logger.error(f"Failed to get group data: {str(e)}")
            return StatusCode.ERROR

    async def get_min_data(self):
        """Get minimal group data
        
        Returns:
            Dictionary containing minimal group data
        """
        try:
            self.elements_missing = self.get_missing_elements()
            self.count = len(self._elements) - len(self.elements_missing)

            self.elements = {
                element.id: element.get_data()
                for element in self._elements.values()
            }

            #TODO: check if this is correct
            return await super().get_data()

        except Exception as e:
            logger.error(f"Failed to get minimal group data: {str(e)}")
            return StatusCode.ERROR
