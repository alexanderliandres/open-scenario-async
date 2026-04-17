import os
import asyncio
import threading
import gi  # type: ignore
gi.require_version('Gst', '1.0')
from gi.repository import Gst, GObject  # type: ignore
from interfaces.basic_interface import BasicInterface
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from typing import Optional, Any

logger = setup_logger(__name__)


class AudioChannel(BasicInterface):

    def __init__(self, _id: Optional[str] = None, description: Optional[str] = None,
                 app: Optional[Any] = None, middleware: Optional[Any] = None):
        try:
            self.current_uri: Optional[str] = None
            self.prev_track: Optional[str] = None
            self.loops: int = 0
            self.muted: bool = False

            self._volume_level: float = 0.3
            self.right_to_right: float = 1.0
            self.right_to_left: float = 0.0
            self.left_to_left: float = 1.0
            self.left_to_right: float = 0.0

            self._source_type: Optional[str] = None
            self.codec: Optional[str] = None
            self._pipeline_type: Optional[str] = None
            self._gst_str: Optional[str] = None

            self._pipeline = None
            self._source = None
            self._parser = None
            self._decoder = None
            self._sink = None
            self._volume = None
            self._mixer = None
            self._converter = None

            self._loop: Optional[asyncio.AbstractEventLoop] = None

            self._stream_codecs = {
                "g722": "rtpg722depay",
                "g726": "rtpg726depay",
                "g729": "rtpg729depay",
                "l16":  "rtpL16depay",
            }

            super().__init__(_id=_id, description=description, app=app,
                             middleware=middleware, interface_name=_id)

            self.sub_type = "audio_channel"
            self.img = "speaker.png"
            self.html = "audio_channel.html"

        except Exception as e:
            logger.error(str(e))

    async def _init(self) -> int:
        try:
            self._loop = asyncio.get_event_loop()

            # Initialise GStreamer once — coordinated via the GStreamer middleware object
            gstreamer = (self.app._obj_container.get("middleware", {}).get("gstreamer")
                         if self.app is not None else None)
            if gstreamer is not None and not gstreamer.loop:
                await self.app.run_in_executor(Gst.init, None)
                t = threading.Thread(target=GObject.MainLoop().run, daemon=True)
                t.start()
                await gstreamer.set_loop()
            elif gstreamer is None and self.app is not None:
                from middleware.gstreamer import GStreamer
                gstreamer = GStreamer(app=self.app)
                await self.app.run_in_executor(Gst.init, None)
                t = threading.Thread(target=GObject.MainLoop().run, daemon=True)
                t.start()
                await gstreamer.set_loop()
                logger.info(f"{self.id}: GStreamer middleware created automatically")

            # Build persistent GStreamer elements in executor (blocking C calls)
            await self.app.run_in_executor(self._create_elements)

            if self.middleware is not None and getattr(self.middleware, "pulse_sink_nr", None) is not None:
                await self.app.run_in_executor(self._set_audio_module)

            await self.add_state_indicator(_id="state", value=self.state, title="State")
            await self.add_state_indicator(_id="volume", value=self._volume_level, title="Volume")
            await self.add_state_indicator(_id="current_uri", value=self.current_uri, title="Current URI")

            self.init_completed = True
            await self.update()
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(str(e))
            self.init_completed = False
            return StatusCode.FAILURE

    # ---- GStreamer element construction (sync, runs in executor) ----

    def _create_elements(self) -> None:
        self._sink      = Gst.ElementFactory.make("pulsesink",       "pulse-sink-card")
        self._volume    = Gst.ElementFactory.make("volume",           "volume")
        self._mixer     = Gst.ElementFactory.make("audiochannelmix",  "mixer")
        self._converter = Gst.ElementFactory.make("audioconvert",     "converter")
        self._sink.set_property("volume", 1.0)
        self._volume.set_property("volume", self._volume_level)

    def _set_audio_module(self) -> None:
        if self._sink is not None and self.middleware.pulse_sink_nr is not None:
            self._sink.set_property("device", self.middleware.pulse_sink_nr)

    # ---- Pipeline builders (sync, called via executor) ----

    def _build_mp3_pipeline(self) -> None:
        self._pipeline = Gst.Pipeline.new("player")
        self._source   = Gst.ElementFactory.make("filesrc",       "source")
        self._parser   = Gst.ElementFactory.make("mpegaudioparse", "parser")
        self._decoder  = Gst.ElementFactory.make("mpg123audiodec", "decoder")

        for el in (self._source, self._parser, self._decoder,
                   self._converter, self._volume, self._mixer, self._sink):
            self._pipeline.add(el)

        self._source.link(self._parser)
        self._parser.link(self._decoder)
        self._decoder.link(self._converter)
        self._converter.link(self._volume)
        self._volume.link(self._mixer)
        self._mixer.link(self._sink)

        self._attach_bus()
        self._pipeline.set_state(Gst.State.READY)

    def _build_wave_pipeline(self) -> None:
        self._pipeline = Gst.Pipeline.new("player")
        self._source   = Gst.ElementFactory.make("filesrc",   "source")
        self._parser   = Gst.ElementFactory.make("wavparse",  "parser")

        for el in (self._source, self._parser, self._converter,
                   self._volume, self._mixer, self._sink):
            self._pipeline.add(el)

        self._source.link(self._parser)
        self._parser.link(self._converter)
        self._converter.link(self._volume)
        self._volume.link(self._mixer)
        self._mixer.link(self._sink)

        self._attach_bus()
        self._pipeline.set_state(Gst.State.READY)

    def _build_rtp_pipeline(self, uri: str, codec: str) -> None:
        depay = self._stream_codecs.get(codec, "rtpg722depay")
        sink_nr = self.middleware.pulse_sink_nr if self.middleware else 0
        self._gst_str = (
            f"rtpsrc name=source uri={uri} ! "
            f"rtpjitterbuffer name=buffer latency=100 ! "
            f"{depay} name=decoder ! decodebin ! "
            f"audioconvert name=converter ! volume name=volume ! "
            f"audiochannelmix name=mixer ! "
            f"pulsesink name=sink device={sink_nr}"
        )
        self._pipeline  = Gst.parse_launch(self._gst_str)
        self._source    = self._pipeline.get_by_name("source")
        self._volume    = self._pipeline.get_by_name("volume")
        self._sink      = self._pipeline.get_by_name("sink")
        self._decoder   = self._pipeline.get_by_name("decoder")
        self._mixer     = self._pipeline.get_by_name("mixer")
        self._converter = self._pipeline.get_by_name("converter")
        self._pipeline.set_state(Gst.State.READY)

        self._volume.set_property("volume", self._volume_level)
        self._apply_balance()

    def _build_rtsp_pipeline(self, uri: str, codec: str,
                             user_id: str, password: str) -> None:
        depay = self._stream_codecs.get(codec, "rtpg726depay")
        sink_nr = self.middleware.pulse_sink_nr if self.middleware else 0
        self._gst_str = (
            f"rtspsrc name=source location={uri} user-id={user_id} "
            f"user-pw={password} latency=0 name=source "
            f"source. ! queue ! rtph264depay ! fakesink "
            f"source. ! {depay} name=decoder ! decodebin ! queue ! "
            f"audioconvert name=converter ! volume name=volume ! "
            f"audiochannelmix name=mixer ! "
            f"pulsesink name=sink device={sink_nr}"
        )
        self._pipeline  = Gst.parse_launch(self._gst_str)
        self._source    = self._pipeline.get_by_name("source")
        self._volume    = self._pipeline.get_by_name("volume")
        self._sink      = self._pipeline.get_by_name("sink")
        self._decoder   = self._pipeline.get_by_name("decoder")
        self._mixer     = self._pipeline.get_by_name("mixer")
        self._converter = self._pipeline.get_by_name("converter")
        self._pipeline.set_state(Gst.State.READY)

        self._volume.set_property("volume", self._volume_level)
        self._apply_balance()

    def _attach_bus(self) -> None:
        bus = self._pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self.on_message)

    # ---- Public async API ----

    async def set_balance(self, left_to_left: float = 1.0, left_to_right: float = 0.0,
                          right_to_right: float = 1.0, right_to_left: float = 0.0) -> int:
        try:
            self.left_to_left   = left_to_left
            self.left_to_right  = left_to_right
            self.right_to_right = right_to_right
            self.right_to_left  = right_to_left
            await self.app.run_in_executor(self._apply_balance)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    def _apply_balance(self) -> None:
        if self._mixer is not None:
            self._mixer.set_property("left-to-left",   self.left_to_left)
            self._mixer.set_property("left-to-right",  self.left_to_right)
            self._mixer.set_property("right-to-left",  self.right_to_left)
            self._mixer.set_property("right-to-right", self.right_to_right)

    async def set_volume(self, volume: float) -> int:
        try:
            self._volume_level = volume
            await self.app.run_in_executor(
                lambda: self._volume.set_property("volume", volume) if self._volume else None
            )
            await self.update_state_indicator(_id="volume", value=self._volume_level)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def enable(self) -> int:
        try:
            await self.app.run_in_executor(
                lambda: self._volume.set_property("mute", self.muted) if self._volume else None
            )
            logger.info(f"enable sink for {self.id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def disable(self) -> int:
        try:
            await self.app.run_in_executor(
                lambda: self._volume.set_property("mute", True) if self._volume else None
            )
            logger.info(f"disable sink for {self.id}")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def mute(self) -> int:
        try:
            await self.app.run_in_executor(
                lambda: self._volume.set_property("mute", True) if self._volume else None
            )
            self.muted = True
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def unmute(self) -> int:
        try:
            await self.app.run_in_executor(
                lambda: self._volume.set_property("mute", False) if self._volume else None
            )
            self.muted = False
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def play(self, uri: Optional[str] = None, loops: int = 0,
                   source_type: str = "file", codec: str = "mp3",
                   user_id: Optional[str] = None, password: Optional[str] = None,
                   cache_file: bool = False) -> int:
        try:
            logger.info(f"play: uri={uri}")

            if cache_file and self.app is not None:
                uri = await self.app.run_in_executor(
                    lambda: self._cache_file(uri, "/mnt/ssd/sounds")
                )

            self.loops = loops
            self.current_uri = uri

            await self.app.run_in_executor(
                lambda: self._setup_pipeline(uri, source_type, codec, user_id, password)
            )

            self.state = "playing"
            await self.update_state_indicator(_id="state", value=self.state)
            await self.update_state_indicator(_id="current_uri", value=self.current_uri)
            await self.update()
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    def _setup_pipeline(self, uri: Optional[str], source_type: str, codec: str,
                        user_id: Optional[str], password: Optional[str]) -> None:
        """Build or reuse the GStreamer pipeline and start playback (sync, runs in executor)."""
        codec = codec.lower()

        if source_type == "rtp":
            self._build_rtp_pipeline(uri=uri, codec=codec)

        elif source_type != self._source_type or codec != self.codec:
            if self._pipeline is not None:
                self._pipeline.set_state(Gst.State.NULL)
            if source_type == "file":
                if codec == "mp3":
                    self._build_mp3_pipeline()
                elif codec == "wav":
                    self._build_wave_pipeline()
            elif source_type == "rtsp":
                self._build_rtsp_pipeline(uri=uri, codec=codec,
                                          user_id=user_id or "admin",
                                          password=password or "password")

        self._source_type = source_type
        self.codec = codec

        if self._source_type == "file":
            if not os.path.exists(uri):
                settings = self.app.get_settings() if hasattr(self.app, "get_settings") else {}
                new_path = os.path.join(settings.get("scenario_path", ""), "sounds", uri)
                if os.path.exists(new_path):
                    uri = new_path
            self._pipeline.set_state(Gst.State.READY)
            self._source.set_property("location", os.path.realpath(uri))

        elif codec in self._stream_codecs or self._source_type == "rtsp":
            self._pipeline.set_state(Gst.State.READY)
            self._source.set_property("uri", uri)

        if self._pipeline is not None:
            self._pipeline.set_state(Gst.State.PLAYING)

    async def stop(self) -> int:
        try:
            self.loops = 0
            self.current_uri = None
            await self.app.run_in_executor(
                lambda: self._pipeline.set_state(Gst.State.READY) if self._pipeline else None
            )
            self.state = "stopped"
            await self.update_state_indicator(_id="state", value=self.state)
            await self.update_state_indicator(_id="current_uri", value=self.current_uri)
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def pause(self) -> int:
        try:
            await self.app.run_in_executor(
                lambda: self._pipeline.set_state(Gst.State.PAUSED) if self._pipeline else None
            )
            self.state = "paused"
            await self.update_state_indicator(_id="state", value=self.state)
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def unpause(self) -> int:
        try:
            await self.app.run_in_executor(
                lambda: self._pipeline.set_state(Gst.State.PLAYING) if self._pipeline else None
            )
            self.state = "playing"
            await self.update_state_indicator(_id="state", value=self.state)
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def is_busy(self) -> bool:
        return self.state not in [None, "stopped", "paused"]

    # ---- GStreamer bus callback (called from GLib thread) ----

    def on_message(self, _bus: Any, message: Any) -> None:
        """GStreamer bus message handler. Schedules coroutines back into the asyncio loop."""
        try:
            t = message.type

            if t == Gst.MessageType.EOS:
                self._pipeline.set_state(Gst.State.NULL)
                self.state = "stopped"
                logger.info(f"{self.id}: EOS")

                if self._loop is not None:
                    asyncio.run_coroutine_threadsafe(self._on_eos(), self._loop)

            elif t == Gst.MessageType.ERROR:
                if self._pipeline is not None:
                    self._pipeline.set_state(Gst.State.NULL)
                self.state = "stopped"
                self.current_uri = None
                self.loops = 0
                err, debug = message.parse_error()
                logger.error(f"GStreamer error: {err} | {debug}")

        except Exception as e:
            logger.error(str(e))

    async def _on_eos(self) -> None:
        """Handle end-of-stream: notify middleware and handle looping."""
        try:
            prev_uri = self.current_uri
            prev_source = self._source_type
            prev_codec = self.codec

            self.current_uri = None
            await self.update_state_indicator(_id="state", value=self.state)
            await self.update_state_indicator(_id="current_uri", value=self.current_uri)
            await self.update()

            if self.middleware is not None:
                await self.middleware.notify(subject="track ended", condition_value=self.id)

            if self.loops > 0:
                self.loops -= 1
                await self.play(uri=prev_uri, loops=self.loops,
                                source_type=prev_source, codec=prev_codec)
            elif self.loops == -1:
                await self.play(uri=prev_uri, loops=-1,
                                source_type=prev_source, codec=prev_codec)

        except Exception as e:
            logger.error(str(e))

    # ---- Helpers ----

    def _cache_file(self, file: Optional[str], target_folder: str) -> Optional[str]:
        """Copy file to local cache and return the cached path (sync)."""
        try:
            if file is None:
                return file
            import shutil
            os.makedirs(target_folder, exist_ok=True)
            dest = os.path.join(target_folder, os.path.basename(file))
            if not os.path.exists(dest):
                shutil.copy2(file, dest)
            return dest
        except Exception as e:
            logger.error(str(e))
            return file

    async def destroy(self) -> int:
        try:
            if self._pipeline is not None:
                await self.app.run_in_executor(
                    lambda: self._pipeline.set_state(Gst.State.NULL)
                )
            return await super().destroy()
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE
