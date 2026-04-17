from middleware.basic_middleware import BasicMiddleware
from utils.features.logger import setup_logger
from utils.features.status_codes import StatusCode
from typing import Optional, Any, Dict

logger = setup_logger(__name__)


class GStreamer(BasicMiddleware):

    def __init__(self, description: Optional[str] = None, _id: Optional[str] = "gstreamer",
                 app: Optional[Any] = None, interfaces: Optional[Dict[str, Any]] = None):
        self.loop = False
        BasicMiddleware.__init__(self, description=description, _id=_id, app=app, interfaces=interfaces)

    async def set_loop(self) -> int:
        """Enable GStreamer loop

        Returns:
            int: StatusCode indicating success
        """
        try:
            self.loop = True
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to set GStreamer loop: {str(e)}")
            return StatusCode.FAILURE
