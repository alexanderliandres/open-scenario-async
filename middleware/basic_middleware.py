from utils.scenario_basic import ScenarioBasic
from utils.features.logger import setup_logger
from typing import Optional, Any, Dict
from utils.features.status_codes import StatusCode


logger = setup_logger(__name__)


class BasicMiddleware(ScenarioBasic):

    def __init__(self, description: Optional[str] = None, _id: Optional[str] = None, app: Optional[Any] = None, 
                 interfaces: Optional[Dict[str, Any]] = None):
        try:
            self._interfaces = interfaces if interfaces is not None else {}
            self._input_interfaces: Dict[str, Any] = {}
            self._output_interfaces: Dict[str, Any] = {}

            ScenarioBasic.__init__(self, init_function=self._init, _id=_id, description=description, app=app,
                                   type="middleware", sub_type="basic_middleware")
            
            if self.app is not None:
                self.app._add_object(obj=self, obj_type="middleware")

        except Exception as e:
            logger.error(str(e))
            self.destroy()
            
    async def create_interface(self, interface_id: str, interface: Any) -> int:
        """Create a new interface and classify it as input, output, or neither.

        Checks `interface.sub_type` for the words "input" or "output" to populate
        `_input_interfaces` or `_output_interfaces` accordingly.

        Args:
            interface_id (str): Unique identifier for the interface
            interface (Any): Interface object to create

        Returns:
            int: StatusCode indicating success/failure
        """
        try:
            if interface_id in self._interfaces:
                logger.warning(f"Interface {interface_id} already exists")
                return StatusCode.FAILURE

            sub_type = getattr(interface, "sub_type", "") or ""
            if "input" in sub_type:
                self._input_interfaces[interface_id] = interface
                logger.debug(f"Registered {interface_id} as input interface")
            elif "output" in sub_type:
                self._output_interfaces[interface_id] = interface
                logger.debug(f"Registered {interface_id} as output interface")
            else:
                logger.debug(f"Interface {interface_id} has no input/output classification (sub_type={sub_type!r})")

            await self.update_interface(interface_id, interface)
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to create interface: {str(e)}")
            return StatusCode.FAILURE

    async def get_input(self, interface_id: str) -> Optional[Any]:
        """Return the input interface registered under the given id, or None."""
        try:
            interface = self._input_interfaces.get(interface_id)
            if interface is None:
                logger.warning(f"Input interface '{interface_id}' not found")
            return interface
        except Exception as e:
            logger.error(str(e))
            return None

    async def get_output(self, interface_id: str) -> Optional[Any]:
        """Return the output interface registered under the given id, or None."""
        try:
            interface = self._output_interfaces.get(interface_id)
            if interface is None:
                logger.warning(f"Output interface '{interface_id}' not found")
            return interface
        except Exception as e:
            logger.error(str(e))
            return None
            
    async def _init(self):
        try:
            for interface in self._interfaces.values():
                await interface.subscribe(obj_uri=await self.get_uri())
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE
            
    async def update_interface(self, interface_id: str, value: Any) -> int:
        """Update an interface."""
        try:
            self._interfaces[interface_id] = value
            await value.subscribe(obj_uri=self.uri, condition_value=interface_id)
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE
        return StatusCode.SUCCESS
        
    async def remove_interface(self, interface_id: str):
        """Remove an interface."""
        if interface_id in self._interfaces:
            await self._interfaces[interface_id].unsubscribe(obj_uri=self.uri)
            self._interfaces.pop(interface_id)
            return StatusCode.SUCCESS
        else:
            return StatusCode.FAILURE

    async def destroy(self):
        try:
            if self.app is not None:
                await self.app.remove_object(_id=self.id, obj_type="middleware")
        except Exception as e:
            logger.error(str(e))
            
    async def handle_notification(self, subject: str, obj_data: Optional[Dict[str, Any]] = None) -> int:
        """
            Receiver side function for handling notifications
        """
        try:
            if subject == "interface_update":
                if obj_data is not None:
                    for interface_id, interface in obj_data.items():
                        await self.update_interface(interface_id, interface)
                        logger.info(f"Updated interface {interface_id} with data: {interface.get_data()}")

            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def notify(self, subject: str = None, condition_value: Optional[str] = None) -> int:
        """
            Sender side function for sending notifications
        """
        try:
            if subject is not None:
                for obj in self._subscribers.values():
                    result = None

                    if condition_value is None:
                        result = await obj["object"].async_call("handle_notification", subject=subject, obj_data=self.get_data())
                    elif obj["condition"].lower() in [str(condition_value).lower()]:
                        data = self.get_data()
                        if condition_value in self._interfaces:
                            data[condition_value] = self._interfaces[condition_value].get_data()
                        result = await obj["object"].async_call("handle_notification", subject=subject, obj_data=data)

            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE
