from typing import Optional, Dict, Any
from elements.basic_element import BasicElement
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from utils.scenario_basic import ScenarioBasic
logger = setup_logger(__name__)

class RoomElement(BasicElement):
    """Room element class that extends BasicElement with audio playback capabilities."""
    
    instances = []

    def __init__(self, app=None, _id=None, description=None, title=None, 
                 components: Dict = None, audio_channels: Dict = None, applications: Dict = None):
        """Initialize a room element.
        
        Args:
            app: Parent application instance
            _id: Unique identifier
            description: Element description
            title: Display title
            components: Dict of component objects
            audio_channels: Dict of audio channel objects
            applications: Dict of application objects
        """

        self._audio_channels = audio_channels or {}
        self._audio_channels_muted = {}
        self.audio_channel_data = None
            
        super().__init__(
            app=app,
            _id=_id, 
            description=description,
            title=title,
            components=components,
            applications=applications
        )

    async def init(self) -> int:
        """Initialize components and register notification receivers."""
        try:
            if not self.is_initiated():
                # Initialize components
                for objects in [self._components, self._audio_channels, self._applications]:
                    if not self._init_objects(objects):
                        return StatusCode.FAILURE

                # Store initial mute states
                for key, value in self._audio_channels.items():
                    if value is not None:
                        self._audio_channels_muted[key] = value.get("muted")

            self._components_initiated = True
            await self.update()
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            self._components_initiated = False
            return StatusCode.FAILURE

    async def handle_notification(self, subject: str, obj_data: Optional[Dict[str, Any]] = None) -> int:
        """Handle notifications from audio channels."""
        try:
            if subject == "track ended" and obj_data and obj_data.get("sub_type") == "audio_channel":
                if self.busy:
                    self.audio_channel_data = obj_data
                    self.busy = False
                    await self.update()
                    await self.notify(subject="track ended")
                    self.audio_channel_data = None
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Error handling notification in {self.id}: {str(e)}")
            return StatusCode.FAILURE

    def exclusive_mute(self) -> int:
        """Mute all audio channels."""
        try:
            for key, value in self._audio_channels.items():
                if value is not None:
                    self._audio_channels_muted[key] = value.get("muted")
                    value.mute(oneway=True)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Error muting audio in {self.id}: {str(e)}")
            return StatusCode.FAILURE

    def exclusive_unmute(self) -> int:
        """Unmute previously muted audio channels."""
        try:
            for key, value in self._audio_channels.items():
                if value is not None and self._audio_channels_muted[key]:
                    self._audio_channels_muted[key] = False
                    value.unmute(oneway=True)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Error unmuting audio in {self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def play_sound(self, audio_channel: Optional[str] = None, uri: Optional[str] = None, 
                  loops: int = 0, source_type: str = "file", codec: str = "mp3",
                  user_id: Optional[str] = None, password: Optional[str] = None,
                  volume: Optional[float] = None, exclusive: bool = False,
                  cache_file: bool = False) -> int:
        """Play audio through specified or all audio channels.
        
        Args:
            audio_channel: Specific channel to play through, or None for all
            uri: URI of the audio file/stream
            loops: Number of times to loop playback
            source_type: Type of audio source
            codec: Audio codec
            user_id: Optional user ID for authentication
            password: Optional password for authentication
            volume: Optional volume level
            exclusive: Whether to request exclusive playback
            cache_file: Whether to cache the audio file
        """
        try:
            if exclusive:
                await self.notify(subject="request exclusive playback")

            if audio_channel in self._audio_channels:
                self._audio_channels[audio_channel].play(
                    uri=uri, loops=loops, source_type=source_type,
                    codec=codec, user_id=user_id, password=password,
                    volume=volume, cache_file=cache_file
                )
            else:
                for value in self._audio_channels.values():
                    value.play(
                        uri=uri, loops=loops, source_type=source_type,
                        codec=codec, user_id=user_id, password=password,
                        volume=volume, cache_file=cache_file
                    )
            
            self.busy = True
            await self.update()

        except Exception as e:
            logger.error(f"Error playing sound in {self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def stop_sound(self) -> int:
        """Stop playback on all audio channels."""
        try:
            for value in self._audio_channels.values():
                value.stop()
            self.busy = False
            await self.update()
            await self.notify(subject="playback stopped")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Error stopping sound in {self.id}: {str(e)}")
            return StatusCode.FAILURE

    def enable_sound(self) -> int:
        """Enable all audio channels."""
        try:
            for value in self._audio_channels.values():
                value.enable()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Error enabling sound in {self.id}: {str(e)}")
            return StatusCode.FAILURE

    def disable_sound(self) -> int:
        """Disable all audio channels."""
        try:
            logger.warning(f"Disabling sound in {self.id}")
            for value in self._audio_channels.values():
                value.disable()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Error disabling sound in {self.id}: {str(e)}")
            return StatusCode.FAILURE
        

    @ScenarioBasic.register_action(title="restore", description="restore element")
    def restore(self) -> int:
        """Restore element to initial state."""
        try:
            # Reset audio channels
            for value in self._audio_channels.values():
                value.enable()
                value.stop()
            
            return super().restore()
        except Exception as e:
            logger.error(f"{self.id}: element could not be restored: {str(e)}")
            return StatusCode.FAILURE