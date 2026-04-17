import datetime
from typing import Dict, Any, Optional
from scripts.basic_script import BasicScript
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger

logger = setup_logger(__name__)

class EscapeRoomScript(BasicScript):
    """Escape room script class for managing escape room scenarios"""

    def __init__(self, _id: Optional[str] = None, description: Optional[str] = None, 
                 app=None, title: Optional[str] = None, assistant=None, 
                 analyzer=None, elements: Dict[str, Any] = {}, acts: Dict[str, Any] = {}):
        """Initialize the EscapeRoomScript
        
        Args:
            _id: Script identifier
            description: Script description 
            app: Parent application instance
            title: Script title
            assistant: Assistant instance
            analyzer: Analyzer instance
            elements: Dictionary of elements
            acts: Dictionary of acts
        """
        try:
            # Initialize parent class
            super().__init__(_id=_id, description=description, app=app, 
                           title=title, assistant=assistant, analyzer=analyzer,
                           elements=elements, acts=acts)
            
            # Escape room specific attributes
            self.room_state = "locked"  # locked, unlocked, completed
            self.time_limit = 60  # Default time limit in minutes
            self.start_time = None
            self.end_time = None
            self.hints_used = 0
            self.max_hints = 3
            
            # Register with app if provided
            if app is not None:
                self.app.add_object(obj=self, obj_type="script")
                
        except Exception as e:
            logger.error(f"Failed to initialize EscapeRoomScript: {str(e)}")

    async def init(self):
        """Initialize escape room script objects and verify dependencies"""
        try:
            # Call parent init first
            init_result = await super().init()
            if init_result != StatusCode.SUCCESS:
                return init_result

            # Additional escape room specific initialization
            self.room_state = "locked"
            self.hints_used = 0
            self.start_time = None
            self.end_time = None
            
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to initialize escape room script: {str(e)}")
            return StatusCode.ERROR

    def get_live_db_data(self) -> Dict[str, Any]:
        """Get data attributes for Parse."""
        result = super().get_live_db_data()
        
        # Add escape room specific data
        result["room_state"] = self.room_state
        result["time_limit"] = self.time_limit
        result["hints_used"] = self.hints_used
        result["max_hints"] = self.max_hints
        
        return result

    async def set_time_limit(self, minutes: int) -> int:
        """Set the time limit for the escape room
        
        Args:
            minutes: Time limit in minutes
            
        Returns:
            Status code
        """
        try:
            if minutes > 0:
                self.time_limit = minutes
                await self.update()
                return StatusCode.SUCCESS
            return StatusCode.ERROR
        except Exception as e:
            logger.error(f"Failed to set time limit: {str(e)}")
            return StatusCode.ERROR

    async def use_hint(self) -> int:
        """Use a hint for the escape room
        
        Returns:
            Status code
        """
        try:
            if self.hints_used < self.max_hints:
                self.hints_used += 1
                await self.update()
                return StatusCode.SUCCESS
            return StatusCode.ERROR
        except Exception as e:
            logger.error(f"Failed to use hint: {str(e)}")
            return StatusCode.ERROR

    def get_remaining_time(self) -> Optional[int]:
        """Get remaining time in minutes
        
        Returns:
            Remaining time in minutes or None if not started
        """
        try:
            if self.start_time is None:
                return None
                
            if self.end_time is not None:
                elapsed = (self.end_time - self.start_time).total_seconds() / 60
            else:
                elapsed = (datetime.datetime.now() - self.start_time).total_seconds() / 60
                
            remaining = self.time_limit - elapsed
            return max(0, int(remaining))
            
        except Exception as e:
            logger.error(f"Failed to get remaining time: {str(e)}")
            return None

    def get_room_stats(self) -> Dict[str, Any]:
        """Get escape room statistics
        
        Returns:
            Dictionary containing room statistics
        """
        try:
            stats = {
                "room_state": self.room_state,
                "time_limit": self.time_limit,
                "hints_used": self.hints_used,
                "max_hints": self.max_hints,
                "remaining_time": self.get_remaining_time()
            }
            
            if self.start_time:
                stats["start_time"] = self.start_time.isoformat()
            if self.end_time:
                stats["end_time"] = self.end_time.isoformat()
                
            return stats
            
        except Exception as e:
            logger.error(f"Failed to get room stats: {str(e)}")
            return {"error": str(e)} 