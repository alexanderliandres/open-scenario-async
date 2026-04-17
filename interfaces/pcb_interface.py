from typing import Optional, Any
from utils.features.logger import setup_logger
from utils.features.status_codes import StatusCode
from .basic_interface import BasicInterface

logger = setup_logger(__name__)

class PcbInterface(BasicInterface):
    """
    Interface class for PCB board communication.
    
    Inherits from BasicInterface to integrate with the scenario framework.
    Uses inherited methods: to_json(), __str__(), get_data(), update()
    """

    def __init__(self, _id: Optional[str] = None, 
                 description: Optional[str] = None,
                 app: Optional[Any] = None,
                 middleware_uri: Optional[str] = None,
                 interface_name: Optional[str] = None):
        """Initialize PCB interface."""
        try:
            super().__init__(_id=_id,
                           description=description,
                           app=app, 
                           middleware_uri=middleware_uri,
                           interface_name=interface_name)

            # Override parent attributes
            self.type = "interface"
            self.sub_type = "pcb_interface"
            self.html = "pcb_interface.html"
            self.img = "pcb_board.png"

            # Initialize PCB-specific state indicators
            self._setup_state_indicators()

        except Exception as e:
            logger.error(f"Failed to initialize {self.__class__.__name__}: {str(e)}")
            self.destroy()
            
            
    async def send_cmd(self, cmd: str) -> int:
        try:
            data = self.get_data()
            data["cmd"] = cmd
            await self._middleware.async_call("handle_notification", subject="send_cmd", obj_data=cmd)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(self.id + ": " + str(e))
            return 500
