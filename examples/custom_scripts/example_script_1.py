from scripts.basic_script import BasicScript
from scripts.features.basic_act import BasicAct
from examples.custom_elements.door import Door
from examples.custom_elements.light import Light
from examples.custom_elements.doorbell import Doorbell
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from typing import Optional, Any

logger = setup_logger(__name__)


class ExampleAct(BasicAct):
    """Act that listens for doorbell rings.
    Light turns on at 50% (first ring), door opens at 100% (second ring)."""

    def __init__(self, app=None, script=None, door: Optional[Door] = None,
                 light: Optional[Light] = None, doorbell: Optional[Doorbell] = None):
        self._door = door
        self._light = light
        self._doorbell = doorbell
        self._ring_count = 0

        super().__init__(app=app, script=script, _id="example_act",
                         title="Example Act", sub_type="example_act")

    async def handle_notification(self, subject: str, obj_data: Optional[Any] = None) -> int:
        try:
            if subject == "doorbell ringing":
                self._ring_count += 1
                return await super().handle_notification(subject=subject, obj_data=obj_data)
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE

    @BasicAct.condition_method(percent=50)
    async def stage_50(self, **_) -> int:
        """Condition met on first ring: turn the light on."""
        if self._ring_count == 1:
            if self._light is not None:
                await self._light.on()
            return StatusCode.SUCCESS
        return StatusCode.FAILURE

    @BasicAct.condition_method(percent=100)
    async def stage_100(self, **_) -> int:
        """Condition met on second ring: ready to complete."""
        if self._ring_count >= 2:
            return StatusCode.SUCCESS
        return StatusCode.FAILURE

    @BasicAct.completion_action()
    async def open_door(self) -> int:
        """Completion action: open the door when the act completes."""
        if self._door is not None:
            await self._door.open()
        return StatusCode.SUCCESS

    async def restore(self) -> int:
        try:
            self._ring_count = 0
            return await super().restore()
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE


class ExampleScript1(BasicScript):
    """Script incorporating a door, a light and a doorbell.

    ExampleAct progression:
      - 1st doorbell ring  →  50%  →  light on
      - 2nd doorbell ring  → 100%  →  door open  →  act complete
    """

    def __init__(self, app=None):
        self.door = Door(app=app, _id="door", title="Front Door")
        self.light = Light(app=app, _id="light", title="Entrance Light")
        self.doorbell = Doorbell(app=app, _id="doorbell", title="Front Doorbell")

        self.example_act = ExampleAct(
            app=app,
            door=self.door,
            light=self.light,
            doorbell=self.doorbell,
        )

        super().__init__(
            app=app,
            _id="example_script_1",
            title="Example Script 1",
            description="Door, light and doorbell demonstration script",
            elements={},
            acts={},
        )

    async def _init(self) -> int:
        try:
            # Register elements and act with the script (guarded — _init may be retried)
            elements = [(self.door, "element"), (self.light, "element"),
                        (self.doorbell, "element"), (self.example_act, "act")]
            for obj, obj_type in elements:
                uri = await obj.get_uri()
                if uri not in self._obj_container[obj_type]:
                    await self.add_object(obj=obj, obj_type=obj_type)
                if not await obj.is_initiated():
                    await obj.run_init(timeout=5)

            result = await super()._init()
            return result
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE
