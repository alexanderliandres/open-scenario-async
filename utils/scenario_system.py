import os
import datetime
from typing import Optional, Dict, Any
from .scenario_basic import ScenarioBasic
from utils.features.logger import setup_logger
from utils.features.status_codes import StatusCode

logger = setup_logger(__name__)
register_action = ScenarioBasic.register_action

class System(ScenarioBasic):
    """System management class for handling OS operations and system settings."""
    
    instances = []

    def __init__(self, description: Optional[str] = None, _id: Optional[str] = None, 
                 settings: Optional[Dict[str, Any]] = None):
        """Initialize System object.
        
        Args:
            description: System description
            _id: Unique identifier
            settings: Dictionary of system settings
        """
        try:
            self.instances.append(self)
            self.audio_devices = None
            self.os_type = settings.get("os_type", "default") if settings else "default"
            self.network_adapter = settings.get("network_adapter") if settings else None

            super().__init__(_id=_id, description=description, type="system", 
                           html="system.html", img="system.png")

            self._settings = settings or {}
            self.active = True

            if self.os_type in ["default", "raspberry os"]:
                from devices.audio_module import AudioModule
                self.audio_devices = AudioModule.pulse_get_audio_cards()

            self.create_task(self.update(), return_result=False)

        except Exception as e:
            logger.error(f"Failed to initialize System: {str(e)}")

    @register_action(title="shutdown system", description="shutdown the system")
    def shut_down(self) -> int:
        """Shutdown the system."""
        try:
            logger.info("Shutting down system")
            os.system('sudo shutdown now')
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to shutdown: {str(e)}")
            return StatusCode.FAILURE

    @register_action(title="reboot system", description="reboot the system")
    def reboot(self) -> int:
        """Reboot the system."""
        try:
            logger.info("Rebooting system")
            os.system('sudo reboot now')
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to reboot: {str(e)}")
            return StatusCode.FAILURE

    @register_action(title="restart service", description="restart SCENARIO service")
    def restart_service(self) -> int:
        """Restart the SCENARIO service."""
        try:
            logger.info("Restarting scenario service")
            service_cmd = "service lightdm restart" if self.os_type == "gui" else "service scenario restart"
            os.system(service_cmd)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to restart service: {str(e)}")
            return StatusCode.FAILURE

    @register_action(title="restart audio", description="restart PulseAudio server")
    def restart_pulse(self) -> int:
        """Restart the PulseAudio server."""
        try:
            os.system('service pulseaudio restart')
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to restart PulseAudio: {str(e)}")
            return StatusCode.FAILURE

    @register_action(title="save logs", description="save system logs")
    def save_logs(self, path: Optional[str] = None) -> int:
        """Save system logs to specified path.
        
        Args:
            path: Custom path to save logs, uses default if None
        """
        try:
            logger.info("Saving system logs")
            date = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            
            # Determine logs path
            base_path = path or self._settings.get("logs_copy_path")
            if not base_path:
                logger.error("No logs path specified")
                return StatusCode.FAILURE
                
            logs_path = os.path.join(base_path, date, self.ip) if not path else os.path.join(path, self.ip)
            
            # Create directory and copy logs
            os.makedirs(logs_path, exist_ok=True)
            os.system(f"cp /var/log/syslog {logs_path}/syslog.log && cp /var/log/scenario/* {logs_path}")
            
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to save logs: {str(e)}")
            return StatusCode.FAILURE

    def change_hostname(self, hostname: Optional[str] = None) -> int:
        """Change system hostname.
        
        Args:
            hostname: New hostname to set
        """
        try:
            if not hostname:
                logger.error("No hostname provided")
                return StatusCode.FAILURE
                
            logger.info(f"Changing hostname to: {hostname}")
            os.system(f'hostname {hostname}')
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to change hostname: {str(e)}")
            return StatusCode.FAILURE