from typing import Optional, Any, Dict
from elements.basic_element import BasicElement
from utils.features.logger import setup_logger
from utils.features.status_codes import StatusCode

logger = setup_logger(__name__)


class Light(BasicElement):
    """A light element that tracks on/off state."""

    instances = []

    def __init__(self, app: Optional[Any] = None, _id: Optional[str] = None,
                 description: Optional[str] = None, title: Optional[str] = None,
                 components: Optional[Dict] = None):
        try:
            self.instances.append(self)
            super().__init__(app=app, _id=_id, description=description, title=title,
                             components=components, sub_type="light",
                             img="light.png", html="light.html")
        except Exception as e:
            logger.error(str(e))

    async def _init(self) -> int:
        try:
            result = await super()._init()
            if result != StatusCode.SUCCESS:
                return result

            await self.add_state_indicator(_id="light_state", value=self.state, title="Light State")
            await self.add_action(method=self.on, title="On", description="Turn the light on", color="positive")
            await self.add_action(method=self.off, title="Off", description="Turn the light off", color="grey")

            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def on(self) -> int:
        """Set light state to 'on' and notify subscribers."""
        try:
            self.state = "on"
            await self.update()
            await self.notify(subject="light on")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def off(self) -> int:
        """Set light state to 'off' and notify subscribers."""
        try:
            self.state = "off"
            await self.update()
            await self.notify(subject="light off")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def update(self) -> int:
        try:
            await self.update_state_indicator(_id="light_state", value=self.state)
            return await super().update()
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE
