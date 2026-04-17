from typing import Optional, Any, Dict
from elements.basic_element import BasicElement
from utils.features.logger import setup_logger
from utils.features.status_codes import StatusCode

logger = setup_logger(__name__)


class Doorbell(BasicElement):
    """A doorbell element that tracks ringing state."""

    instances = []

    def __init__(self, app: Optional[Any] = None, _id: Optional[str] = None,
                 description: Optional[str] = None, title: Optional[str] = None,
                 components: Optional[Dict] = None):
        try:
            self.instances.append(self)
            super().__init__(app=app, _id=_id, description=description, title=title,
                             components=components, sub_type="doorbell",
                             img="doorbell.png", html="doorbell.html")
        except Exception as e:
            logger.error(str(e))

    async def _init(self) -> int:
        try:
            result = await super()._init()
            if result != StatusCode.SUCCESS:
                return result

            await self.add_state_indicator(_id="doorbell_state", value=self.state, title="Doorbell State")
            await self.add_action(method=self.ring, title="Ring", description="Ring the doorbell", color="positive")

            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def ring(self) -> int:
        """Set doorbell state to 'ringing' and notify subscribers."""
        try:
            self.state = "ringing"
            await self.update()
            await self.notify(subject="doorbell ringing")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def update(self) -> int:
        try:
            await self.update_state_indicator(_id="doorbell_state", value=self.state)
            return await super().update()
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE
