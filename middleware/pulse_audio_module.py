import os
import pulsectl
from middleware.basic_middleware import BasicMiddleware
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from typing import Optional, Any

logger = setup_logger(__name__)


class PulseAudioModule(BasicMiddleware):

    def __init__(self, _id: Optional[str] = None, app: Optional[Any] = None,
                 description: Optional[str] = None, default_volume: float = 1.0,
                 card_name: Optional[str] = None, set_default: bool = False):
        try:
            os.putenv('SDL_AUDIODRIVER', "pulse")

            self.default_volume = default_volume
            self._card_name = card_name
            self._set_default = set_default

            self.pulse_card_name = None
            self.pulse_sink_nr = None
            self.img = "equalizer.png"

            super().__init__(_id=_id, app=app, description=description)
            self.sub_type = "audio_module"

        except Exception as e:
            logger.error(str(e))

    async def _init(self) -> int:
        try:
            result = await self.app.run_in_executor(self._connect_pulse)
            if result != StatusCode.SUCCESS:
                return StatusCode.FAILURE

            if self._card_name is not None:
                await self.pulse_set_audio_card(card_name=self._card_name, set_default=self._set_default)

            await self.add_state_indicator(_id="audio_card", value=self.pulse_card_name, title="Card name")
            await self.add_state_indicator(_id="channels", value=len(self._interfaces), title="Channels")
            await self.update()

            logger.info(f"PulseAudioModule {self.id} initialised")
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    def _connect_pulse(self) -> int:
        """Verify PulseAudio is reachable (sync, runs in executor)."""
        try:
            with pulsectl.Pulse('volume-manager', server=self.ip) as pulse:
                pulse.sink_list()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    # ---- Channel management ----

    async def add_channel(self, _id: str, description: Optional[str] = None) -> int:
        try:
            from middleware.internal_interfaces.audio_channel import AudioChannel
            channel = AudioChannel(_id=_id, description=description, app=self.app, middleware=self)
            await channel.run_init()
            await self.create_interface(interface_id=_id, interface=channel)
            await self.update_state_indicator(_id="channels", value=len(self._interfaces))
            await self.update()
            logger.info(f"Added audio channel: {_id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    # ---- Channel operations (delegated to by AudioChannel) ----

    async def set_channel_volume(self, channel_id: str, volume: float) -> int:
        try:
            logger.info(f"set_channel_volume: channel={channel_id} volume={volume}")
            sink_nr = self.pulse_sink_nr
            return await self.app.run_in_executor(
                lambda: self._pulse_set_volume(sink_nr, volume)
            )
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def set_channel_balance(self, channel_id: str, left_to_left: float = 1.0,
                                  left_to_right: float = 0.0, right_to_right: float = 1.0,
                                  right_to_left: float = 0.0) -> int:
        try:
            logger.info(f"set_channel_balance: channel={channel_id}")
            sink_nr = self.pulse_sink_nr
            return await self.app.run_in_executor(
                lambda: self._pulse_set_balance(sink_nr, left_to_left, left_to_right,
                                                right_to_right, right_to_left)
            )
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def mute_channel(self, channel_id: str) -> int:
        try:
            logger.info(f"mute_channel: {channel_id}")
            sink_nr = self.pulse_sink_nr
            return await self.app.run_in_executor(
                lambda: self._pulse_mute(sink_nr, mute=True)
            )
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def unmute_channel(self, channel_id: str) -> int:
        try:
            logger.info(f"unmute_channel: {channel_id}")
            sink_nr = self.pulse_sink_nr
            return await self.app.run_in_executor(
                lambda: self._pulse_mute(sink_nr, mute=False)
            )
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def play_channel(self, channel_id: str, uri: Optional[str] = None, _loops: int = 0,
                           _source_type: str = "file", _codec: str = "mp3",
                           _user_id: Optional[str] = None, _password: Optional[str] = None,
                           _cache_file: bool = False) -> int:
        """Playback entry point — override in a GStreamer subclass."""
        try:
            logger.info(f"play_channel: channel={channel_id} uri={uri}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def stop_channel(self, channel_id: str) -> int:
        try:
            logger.info(f"stop_channel: {channel_id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def pause_channel(self, channel_id: str) -> int:
        try:
            logger.info(f"pause_channel: {channel_id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def unpause_channel(self, channel_id: str) -> int:
        try:
            logger.info(f"unpause_channel: {channel_id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def enable_channel(self, channel_id: str) -> int:
        try:
            logger.info(f"enable_channel: {channel_id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def disable_channel(self, channel_id: str) -> int:
        try:
            logger.info(f"disable_channel: {channel_id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    # ---- PulseAudio sync helpers (run in executor) ----

    def _pulse_set_volume(self, sink_nr: Optional[int], volume: float) -> int:
        try:
            with pulsectl.Pulse('volume-manager', server=self.ip) as pulse:
                sink_list = pulse.sink_list()
                if sink_nr is not None and sink_nr < len(sink_list):
                    pulse.volume_set_all_chans(sink_list[sink_nr], volume)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    def _pulse_set_balance(self, sink_nr: Optional[int], left_to_left: float,
                           _left_to_right: float, right_to_right: float,
                           _right_to_left: float) -> int:
        try:
            with pulsectl.Pulse('volume-manager', server=self.ip) as pulse:
                sink_list = pulse.sink_list()
                if sink_nr is not None and sink_nr < len(sink_list):
                    sink = sink_list[sink_nr]
                    vol = sink.volume
                    vol.values[0] = left_to_left
                    vol.values[1] = right_to_right
                    pulse.volume_set(sink, vol)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    def _pulse_mute(self, sink_nr: Optional[int], mute: bool) -> int:
        try:
            with pulsectl.Pulse('volume-manager', server=self.ip) as pulse:
                sink_list = pulse.sink_list()
                if sink_nr is not None and sink_nr < len(sink_list):
                    pulse.mute(sink_list[sink_nr], mute)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    # ---- Card / device management ----

    @staticmethod
    def pulse_get_audio_cards() -> list:
        try:
            resp = []
            with pulsectl.Pulse('volume-manager') as pulse:
                for idx, sink in enumerate(pulse.sink_list()):
                    data = {
                        "card_nr": idx,
                        "card_name": sink.proplist.get('alsa.card_name'),
                        "card_id": sink.proplist.get('alsa.id'),
                        "form_factor": sink.proplist.get('device.form_factor'),
                        "device_bus": sink.proplist.get('device.bus_path'),
                    }
                    if sink.proplist.get("device.serial") is not None:
                        data["device_serial"] = sink.proplist.get("device.serial")
                    if sink.proplist.get("device.vendor.id") is not None:
                        data["device_vendor_id"] = sink.proplist.get("device.vendor.id")
                    resp.append(data)
            return resp
        except Exception as e:
            logger.error(str(e))
            return []

    async def pulse_set_audio_card(self, card_nr: Optional[int] = None,
                                   card_name: Optional[str] = None,
                                   device_vendor_id: Optional[str] = None,
                                   set_default: bool = False) -> int:
        try:
            result = await self.app.run_in_executor(
                lambda: self._pulse_set_audio_card(card_nr, card_name, device_vendor_id, set_default)
            )
            if result == StatusCode.SUCCESS:
                await self.update_state_indicator(_id="audio_card", value=self.pulse_card_name)
                await self.update()
            return result
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    def _pulse_set_audio_card(self, card_nr: Optional[int], card_name: Optional[str],
                              device_vendor_id: Optional[str], set_default: bool) -> int:
        try:
            sink = None
            cnr = 0
            with pulsectl.Pulse('volume-manager', server=self.ip) as pulse:
                sink_list = pulse.sink_list()
                for idx, s in enumerate(sink_list):
                    if device_vendor_id is not None:
                        if s.proplist.get("device.vendor.id") == device_vendor_id:
                            sink = s
                            cnr = sink_list[idx].index
                            break
                    elif card_name is not None and card_name == s.proplist.get('alsa.card_name'):
                        sink = s
                        cnr = sink_list[idx].index
                        break

                if card_nr is not None and sink is None and isinstance(card_nr, int):
                    sink = sink_list[card_nr]
                    cnr = card_nr

                if sink is not None:
                    logger.info(f"SET PULSE SINK TO: {sink.proplist.get('alsa.long_card_name').lower()}")
                    if set_default:
                        pulse.default_set(sink)
                    pulse.volume_set_all_chans(sink, self.default_volume)
                    self.pulse_card_name = sink.proplist.get("alsa.long_card_name")
                    self.pulse_sink_nr = cnr

            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def pulse_set_application_volume(self, application_name: Optional[str] = None,
                                           volume: Optional[float] = None) -> int:
        try:
            if application_name is not None and volume is not None:
                await self.app.run_in_executor(
                    lambda: self._pulse_set_application_volume(application_name, volume)
                )
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    def _pulse_set_application_volume(self, application_name: str, volume: float) -> int:
        try:
            with pulsectl.Pulse('volume-manager') as pulse:
                for sink_input in pulse.sink_input_list():
                    if application_name in sink_input.proplist.get("application.name", ""):
                        pulse.volume_set_all_chans(sink_input, volume)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def destroy(self) -> int:
        try:
            return await super().destroy()
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE
