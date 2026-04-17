from typing import Optional, Any, Dict
from elements.basic_element import BasicElement
from utils.features.logger import setup_logger
from utils.features.status_codes import StatusCode

logger = setup_logger(__name__)


class Door(BasicElement):
    """A door element that tracks open/closed state."""

    instances = []

    def __init__(self, app: Optional[Any] = None, _id: Optional[str] = None,
                 description: Optional[str] = None, title: Optional[str] = None,
                 components: Optional[Dict] = None):
        try:
            self.instances.append(self)
            super().__init__(app=app, _id=_id, description=description, title=title,
                             components=components, sub_type="door",
                             img="door.png", html="door.html")
        except Exception as e:
            logger.error(str(e))

    async def _init(self) -> int:
        try:
            result = await super()._init()
            if result != StatusCode.SUCCESS:
                return result

            await self.add_state_indicator(_id="door_state", value=self.state, title="Door State")
            await self.add_action(method=self.open, title="Open", description="Open the door", color="positive")
            await self.add_action(method=self.close, title="Close", description="Close the door", color="negative")

            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def open(self) -> int:
        """Set door state to 'open' and notify subscribers."""
        try:
            self.state = "open"
            await self.update()
            await self.notify(subject="door opened")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def close(self) -> int:
        """Set door state to 'closed' and notify subscribers."""
        try:
            self.state = "closed"
            await self.update()
            await self.notify(subject="door closed")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def update(self) -> int:
        try:
            await self.update_state_indicator(_id="door_state", value=self.state)
            return await super().update()
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE
