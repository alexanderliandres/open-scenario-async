import socket
import asyncio
import datetime
import random
from middleware.basic_middleware import BasicMiddleware
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from typing import Optional, Any

logger = setup_logger(__name__)


class TcpIpDevice(BasicMiddleware):

    def __init__(self, _id: Optional[str] = None, description: Optional[str] = None,
                 target_ip: Optional[str] = None, target_host: Optional[str] = None,
                 target_port: int = 6666, app: Optional[Any] = None):
        try:
            self.inputs: dict = {}
            self.outputs: dict = {}

            self._target_ip = target_ip if target_ip is not None else self._resolve_hostname(target_host)
            self._target_host = target_host
            self._target_port = target_port

            self.dev_data = {
                "_id": _id,
                "domain_name": target_host,
                "ip": self._target_ip,
                "port": target_port,
            }

            self._last_watchdog_call: Optional[datetime.datetime] = None
            self._prev_watchdog_call: Optional[datetime.datetime] = None

            super().__init__(_id=_id, description=description, app=app)
            self.sub_type = "tcp_device"
            self.html = "tcp_ip_device.html"
            self.img = "scenario_leaf.jpg"

        except Exception as e:
            logger.error(str(e))

    async def _init(self) -> int:
        try:
            await self.add_state_indicator(_id="device_type", value=self.sub_type, title="Device type")
            await self.add_state_indicator(_id="inputs", value=len(self.inputs), title="Inputs")
            await self.add_state_indicator(_id="outputs", value=len(self.outputs), title="Outputs")

            await asyncio.sleep(2)
            await self.set_master_ip()
            await self.get_all_inputs()
            await self.get_inputs_state()
            await self.get_all_outputs()
            await self.get_outputs_state()

            await self.update_state_indicator(_id="inputs", value=len(self.inputs))
            await self.update_state_indicator(_id="outputs", value=len(self.outputs))

            self.init_completed = True
            await self.update()

            self._create_task(self._watchdog())
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"{self.id}: device could not be initiated: {str(e)}")
            self.init_completed = False
            return StatusCode.FAILURE

    # ---- Watchdog ----

    async def _watchdog(self) -> None:
        wd_cycle = 0
        cycle_time = 5
        alarm_level = None

        while True:
            wd_cycle += 1
            alert_id = self.id + "_wd_call_loss"

            if self._last_watchdog_call is not None:
                seconds = int((datetime.datetime.now() - self._last_watchdog_call).total_seconds())

                if seconds >= 30:
                    if seconds <= 60:
                        alarm_level = "concerned"
                        message = f"no response after {seconds} seconds"
                        logger.warning(f"{self.id}: {alarm_level} | {message}")

                    elif 0 <= (seconds % 30) < 5:
                        alarm_level = "critical"
                        message = f"no response after {seconds} seconds. Trying to init again."
                        if hasattr(self.app, "alert"):
                            self.app.alert(alert_id=alert_id, obj=self.dev_data,
                                           level=alarm_level, message=message)

                        if self.init_completed:
                            self.init_completed = False
                            self._create_task(self.run_init())

                elif alarm_level is not None:
                    alarm_level = None
                    if hasattr(self.app, "alert"):
                        self.app.alert(alert_id=alert_id, obj=self.dev_data,
                                       level=alarm_level, message="WD call returned.")

            elif (wd_cycle % 4) == 0:
                message = f"{self.uri} did not respond after {cycle_time * wd_cycle} seconds"
                if hasattr(self.app, "alert"):
                    self.app.alert(alert_id=alert_id, obj=self.dev_data,
                                   level="critical", message=message)

            await asyncio.sleep(cycle_time)

    # ---- I/O discovery ----

    async def get_all_inputs(self) -> int:
        try:
            response = await self._send_cmd("get_all_inputs")
            if isinstance(response, str):
                r_array = response.split("=")
                if len(r_array) == 2 and r_array[0] == "INPUTS":
                    for pin in r_array[1].replace("\r", "").split(","):
                        self.inputs[pin] = None
                await self.update()
                return StatusCode.SUCCESS
            raise ValueError("unexpected response")
        except Exception as e:
            logger.error(str(e))
            raise Exception("INPUTS COULD NOT BE RETRIEVED")

    async def get_all_outputs(self) -> int:
        try:
            response = await self._send_cmd("get_all_outputs")
            if isinstance(response, str):
                r_array = response.split("=")
                if len(r_array) == 2 and r_array[0] == "OUTPUTS":
                    for pin in r_array[1].replace("\r", "").split(","):
                        self.outputs[pin] = None
                await self.update()
                return StatusCode.SUCCESS
            raise ValueError("unexpected response")
        except Exception as e:
            logger.error(str(e))
            raise Exception("OUTPUTS COULD NOT BE RETRIEVED")

    async def get_outputs_state(self) -> int:
        try:
            cmd_result = await self._send_cmd("get_outputs_state")
            if cmd_result.startswith("H="):
                for output in self.outputs:
                    self.outputs[output] = 1 if output in cmd_result else 0
                    await self.notify(subject="interface state received", condition_value=output)
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            raise Exception("OUTPUT STATE COULD NOT BE RETRIEVED")

    async def get_inputs_state(self) -> int:
        try:
            cmd_result = await self._send_cmd("get_inputs_state")
            if cmd_result.startswith("H="):
                for pin in self.inputs:
                    self.inputs[pin] = 1 if pin in cmd_result else 0
                    await self.update()
                    await self.notify(subject="interface state received", condition_value=pin)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            raise Exception("INPUT STATE COULD NOT BE RETRIEVED")

    # ---- Pin accessors ----

    def get_input(self, input_pin: Optional[str] = None) -> Optional[int]:
        try:
            return self.inputs[input_pin]
        except KeyError:
            logger.warning(f"input {input_pin} not found")
            raise Exception("INPUT STATE COULD NOT BE RETRIEVED")

    def get_output(self, output_pin: Optional[str] = None) -> Optional[int]:
        try:
            return self.outputs[output_pin]
        except KeyError:
            logger.warning(f"output {output_pin} not found")
            raise Exception("OUTPUT STATE COULD NOT BE RETRIEVED")

    async def retrieve_input_state(self, input_pin: Optional[str] = None) -> int:
        try:
            response = await self._send_cmd(f"get {input_pin}")
            self.inputs[input_pin] = 1 if isinstance(response, str) and "HIGH" in response else 0
            await self.update()
            await self.notify(subject="input value received", condition_value=input_pin)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def retrieve_output_state(self, output_pin: Optional[str] = None) -> int:
        try:
            result = await self._send_cmd(f"get {output_pin}")
            if isinstance(result, str):
                self.outputs[output_pin] = 1 if "HIGH" in result else 0
                await self.update()
                await self.notify(subject="output value received", condition_value=output_pin)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    # ---- Output control ----

    async def set_output(self, output_pin: Optional[str] = None) -> int:
        try:
            result = await self._send_cmd(f"set {output_pin} HIGH")
            if isinstance(result, str) and len(result) > 0:
                logger.info(f"{self.uri}: {output_pin} set")
                self.outputs[output_pin] = 1
                await self.notify(subject="output set", condition_value=output_pin)
                await self.update()
                return StatusCode.SUCCESS
            await self.update()
            return StatusCode.FAILURE
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            await self.update()
            return StatusCode.FAILURE

    async def unset_output(self, output_pin: Optional[str] = None) -> int:
        try:
            result = await self._send_cmd(f"set {output_pin} LOW")
            if isinstance(result, str) and len(result) > 0:
                logger.info(f"{self.uri}: {output_pin} unset")
                self.outputs[output_pin] = 0
                await self.notify(subject="output unset", condition_value=output_pin)
                await self.update()
                return StatusCode.SUCCESS
            await self.update()
            return StatusCode.FAILURE
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            await self.update()
            return StatusCode.FAILURE

    async def set_interface(self, interface_pin: Optional[str] = None) -> int:
        try:
            if isinstance(interface_pin, str):
                if interface_pin in self.outputs:
                    return self.get_output(output_pin=interface_pin)
                elif interface_pin in self.inputs:
                    return self.get_input(input_pin=interface_pin)
            return StatusCode.FAILURE
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def set_master_ip(self) -> int:
        try:
            master_ip = self.app.ip if self.app is not None else ""
            logger.info(f"Setting MASTER IP for {self.id} to: {master_ip}")
            await self._send_cmd(f"set_master_ip {master_ip}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def send_cmd(self, cmd: str) -> int:
        try:
            await self._send_cmd(cmd=cmd)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    # ---- Inbound message handler ----

    async def in_action(self, message: str) -> None:
        try:
            if message.startswith("WATCHDOG") or message.startswith("WD"):
                self._prev_watchdog_call = self._last_watchdog_call
                self._last_watchdog_call = datetime.datetime.now()
            else:
                logger.info(f"{self.uri}: {message}")
        except Exception as e:
            logger.error(str(e))

    # ---- TCP transport ----

    async def _send_cmd(self, cmd: str, attempt: int = 0) -> str:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self._target_ip, self._target_port),
                timeout=5.0
            )
            writer.write((cmd + "\n").encode())
            await writer.drain()
            response = await asyncio.wait_for(reader.read(4096), timeout=5.0)
            writer.close()
            await writer.wait_closed()
            return response.decode().strip()
        except Exception as e:
            if attempt < 5:
                await asyncio.sleep(random.random())
                return await self._send_cmd(cmd, attempt + 1)
            logger.error(str(e))
            return ""

    @staticmethod
    def _resolve_hostname(hostname: Optional[str]) -> Optional[str]:
        try:
            if hostname is not None:
                return socket.gethostbyname(hostname)
        except Exception as e:
            logger.error(str(e))
        return None

    async def destroy(self) -> int:
        try:
            return await super().destroy()
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE


class CustomTcpIpDevice(TcpIpDevice):

    def __init__(self, _id: Optional[str] = None, description: Optional[str] = None,
                 target_ip: Optional[str] = None, target_host: Optional[str] = None,
                 target_port: int = 6666, app: Optional[Any] = None):
        try:
            super().__init__(_id=_id, description=description, target_ip=target_ip,
                             target_host=target_host, target_port=target_port, app=app)
            self.sub_type = "custom_tcp_ip_device"
            self.rfid: Optional[str] = None
            self.last_cmd_call: Optional[datetime.datetime] = None

        except Exception as e:
            logger.error(str(e))

    async def in_action(self, message: str) -> None:
        try:
            await super().in_action(message)

            if message.startswith("WATCHDOG") or message.startswith("WD"):
                if (self._prev_watchdog_call is not None and
                        (self._last_watchdog_call - self._prev_watchdog_call).total_seconds() > 20):
                    await self.get_outputs_state()
                    await self.get_inputs_state()
                    await self.update()
                return

            interface = None
            state = None
            message_array = message.split(" ")

            for word in message_array:
                if any(word.startswith(elem) for elem in ["R", "D", "A", "I"]):
                    interface = word
                if "New Value" in message:
                    if "HIGH" in word:
                        state = 1
                    if "LOW" in word:
                        state = 0

            if "New aValue" in message or "ADC" in message:
                state = int(message_array[-1])

            if interface in self.inputs:
                self.inputs[interface] = state
                await self.update()
                await self.notify(subject="interface state changed", condition_value=interface)

            if interface in self.outputs:
                self.outputs[interface] = state
                await self.update()
                await self.notify(subject="interface state changed", condition_value=interface)

            if message.startswith("tx_"):
                await self.notify(subject=message, condition_value="tx")

            if "RFID=" in message or "newrfid=" in message:
                self.rfid = message.split("=")[-1]
                await self.notify(subject="RFID action", condition_value="rfid")

        except Exception as e:
            logger.error(str(e))
