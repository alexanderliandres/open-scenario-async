import asyncio
import datetime
from utils.scenario_basic import ScenarioBasic
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger

logger = setup_logger(__name__)


class Assistant(ScenarioBasic):

    def __init__(self, app=None, script=None, _id=None, description=None, title=None):
        try:
            self.title = title
            self.script = script
            self.register = {}
            self.mode = "disabled"
            self.modes = ["disabled", "auto", "manual"]
            self._act_tolerance = 1
            self._game_tolerance = 1.1

            self.start_date = None
            self.finish_date = None

            self._action_protocol = {
                "hints": {
                    "proposed": {},
                    "executed": {},
                    "declined": {}
                },
                "game process": {}
            }
            self.protocol_data = {}
            self.rating = {}

            super().__init__(init_function=self._init, _id=_id, description=description,
                             app=app, type="assistant")

            if app is not None:
                app._add_object(obj=self, obj_type="assistant")

        except Exception as e:
            logger.error(str(e))

    async def _init(self):
        try:
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def save_rating(self):
        try:
            pass
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def remove_notes(self, force=False):
        try:
            for key, value in self._action_protocol["hints"]["proposed"].items():
                if not await value["act"].is_active() or force:
                    await self.script.remove_note(_id=key, note_type="assistant")
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def restore(self):
        try:
            await self.remove_notes(force=True)

            self._act_tolerance = 1
            self._game_tolerance = 1.1

            self._action_protocol = {
                "hints": {
                    "proposed": {},
                    "executed": {},
                    "declined": {}
                },
                "game process": {}
            }
            self.protocol_data = {}

            self.start_date = None
            self.finish_date = None
            self.state = "restored"
            await self.update()
            await self.notify(subject="confirm restore")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def set_mode(self, mode="disabled"):
        try:
            self.mode = mode
            if (self.mode in ["auto", "manual"] and self.script.state == "running"
                    and (self.state is None or self.state != "running")):
                await self.run()

            await self.update()
            await self.script.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def run(self):
        try:
            self.state = "running"
            await self.update()

            self.rating = {
                "steps": None,
                "total": None
            }

            self._create_task(self.check_acts())
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(str(e))
            return StatusCode.FAILURE

    async def check_acts(self):
        try:
            while self.script.state == "running" and self.mode != "disabled":

                act_pick = None

                acts = await self.script.get_acts()
                for key, value in acts.items():
                    if await value.is_active() and await value.get("sub_type") == "riddle":
                        act_pick = value
                        break

                if act_pick is not None:
                    await self.serve_act(act=act_pick)

                await asyncio.sleep(5)

            self.state = "disabled"
            await self.update()
        except Exception as e:
            logger.error(str(e))

    async def get_info_data(self):
        try:
            data = dict()
            data["protocol"] = {}
            data["total_hints"] = 0
            data["total_score"] = 0.0

            acts = await self.script.get_acts()
            for key, value in acts.items():
                if await value.get("sub_type") == "riddle":
                    data["total_score"] += value.score

            for key, value in self._action_protocol["hints"]["executed"].items():
                step_name = value.get("step_name")
                if step_name not in data["protocol"]:
                    data["protocol"][step_name] = {"hints": []}

                data["protocol"][step_name]["hints"].append(value.get("hint_level"))
                data["total_hints"] += 1

            return data
        except Exception as e:
            logger.error(str(e))

    async def get_protocol_data(self):
        try:
            data = {
                "hints": {
                    "proposed": {},
                    "executed": {},
                    "declined": {}
                },
                "game process": {}
            }

            for key, value in self._action_protocol["hints"].items():
                for k, v in value.items():
                    act_id = await v.get("act").get("id")
                    item = {
                        "date": v.get("date"),
                        "step_name": act_id,
                        "hint_level": v.get("hint").get("level")
                    }
                    data["hints"][key][k] = item

            return data
        except Exception as e:
            logger.error(str(e))

    async def update(self):
        try:
            return await super().update()
        except Exception as e:
            logger.error(str(e))

    async def solve_act_action(self, act_id=None):
        try:
            if act_id is not None:
                act = None

                acts = await self.script.get_acts()
                for key, value in acts.items():
                    if await value.get("id") == act_id:
                        act = value
                        break

                if act is not None:
                    act_obj_id = await act.get("id")
                    for key, value in act.hints.items():
                        hint_id = act_obj_id + "_hint_level_" + str(key)
                        await self.script.remove_note(_id=hint_id, note_type="assistant")

                    hint_id = act_obj_id + "_solve"
                    await self.script.remove_note(_id=hint_id, note_type="assistant")

        except Exception as e:
            logger.error(str(e))

    async def run_hint(self, act=None, hint=None):
        try:
            if act is not None and hint is not None:
                if self.mode is not None and self.mode != "disabled":
                    hint_record = {"date": datetime.datetime.now(), "act": act, "hint": hint}
                    hint_id = hint.get("_id")

                    if self.mode == "auto" and not await self.in_hints(key=hint_id):
                        self._action_protocol["hints"]["executed"][hint_id] = hint_record
                        self._create_task(getattr(act, hint.get("method").__name__)())
                        await self.script.upload_protocol_data()
                    elif self.mode == "manual" and not await self.in_hints(key=hint_id):
                        self._action_protocol["hints"]["proposed"][hint_id] = hint_record
                        parameters = {
                            "step_name": await act.get("id"),
                            "hint_level": hint.get("level"),
                            "uri": self.uri,
                        }
                        await self.script.add_note(
                            _id=hint_id, note_type="assistant",
                            title=hint.get("title"), description=hint.get("description"),
                            parameters=parameters
                        )
        except Exception as e:
            logger.error(str(e))

    async def solve_act(self, act=None):
        try:
            remaining_game_time, remaining_step_time, step_running_time, game_running_time = await self.calc_times(act=act)
            if act is not None and await act.optimize_completion(act_running_time=step_running_time) == StatusCode.SUCCESS:

                act_id = await act.get("id")
                hint = {
                    "method": act.complete,
                    "hint_level": "solve",
                    "title": "solve act",
                    "description": "solve act and jump to the next act",
                    "_id": act_id + "_solve"
                }

                hint_record = {"date": datetime.datetime.now(), "act": act, "hint": hint}

                if self.mode == "auto":
                    self._action_protocol["hints"]["executed"][hint.get("_id")] = hint_record
                    await act.complete(log=True)
                    await self.script.upload_protocol_data()
                elif self.mode == "manual" and not await self.in_hints(key=hint.get("_id")):
                    self._action_protocol["hints"]["proposed"][hint.get("_id")] = hint_record

                    parameters = {
                        "step_name": act_id,
                        "hint_level": "solve",
                        "uri": self.uri,
                    }

                    await self.script.add_note(
                        _id=hint.get("_id"), note_type="assistant",
                        title=hint.get("title"), description=hint.get("description"),
                        parameters=parameters
                    )

        except Exception as e:
            logger.error(str(e))

    async def in_hints(self, key=None):
        try:
            if key is not None:
                for k in self._action_protocol["hints"]:
                    if key in self._action_protocol["hints"][k]:
                        return True
            return False
        except Exception as e:
            logger.error(str(e))

    async def accept_proposal(self, _id=None):
        try:
            if _id is not None and _id in self._action_protocol["hints"]["proposed"]:
                self._action_protocol["hints"]["executed"][_id] = self._action_protocol["hints"]["proposed"][_id]

                act = self._action_protocol["hints"]["proposed"][_id]["act"]
                hint = self._action_protocol["hints"]["proposed"][_id]["hint"]

                if hint.get("method").__name__ == "complete":
                    self._create_task(getattr(act, hint.get("method").__name__)(log=True))
                else:
                    self._create_task(getattr(act, hint.get("method").__name__)())

                del self._action_protocol["hints"]["proposed"][_id]
                await self.script.upload_protocol_data()
            await self.script.remove_note(_id=_id, note_type="assistant")
        except Exception as e:
            logger.error(str(e))

    async def decline_proposal(self, _id=None):
        try:
            logger.info(f"decline proposal {_id}")
            if _id is not None and _id in self._action_protocol["hints"]["proposed"]:
                self._action_protocol["hints"]["declined"][_id] = self._action_protocol["hints"]["proposed"][_id]
                del self._action_protocol["hints"]["proposed"][_id]
                await self.script.upload_protocol_data()
            await self.script.remove_note(_id=_id, note_type="assistant")
        except Exception as e:
            logger.error(str(e))

    async def calc_times(self, act=None):
        try:
            factor = 1 if not self.script.debug_mode else 4
            now = datetime.datetime.now()
            game_running_time = (now - self.script.start_time).total_seconds() * factor
            step_running_time = (now - act.activation_date).total_seconds() * factor

            remaining_step_time = act.max_duration - step_running_time
            remaining_game_time = self.script.game_duration * 60 * self._game_tolerance - game_running_time

            return remaining_game_time, remaining_step_time, step_running_time, game_running_time

        except Exception as e:
            logger.error(str(e))

    async def serve_act(self, act=None):
        try:
            remaining_game_time, remaining_step_time, step_running_time, game_running_time = await self.calc_times(act=act)

            remaining_steps_duration = 0.0
            following_acts = None
            acts = await self.script.get_acts()
            act_id = await act.get("id")

            for key, value in acts.items():
                if (not await value.is_completed() and await value.get("id") != act_id
                        and value.max_duration is not None and not await value.is_extra_act()):
                    remaining_steps_duration += float(value.max_duration)

                if following_acts is not None:
                    following_acts.append(key)
                elif await value.get("id") == act_id:
                    following_acts = []

            time_excess = remaining_game_time - remaining_steps_duration - remaining_step_time
            self._act_tolerance = 1.0

            if time_excess > 0:
                following_acts_duration = 0.0

                for i in range(2):
                    if i < len(following_acts):
                        following_acts_duration += acts[following_acts[i]].max_duration

                if following_acts_duration > 0.0:
                    self._act_tolerance = 1.0 + (0.7 * time_excess / following_acts_duration)
                else:
                    self._act_tolerance = 1.0 + (0.7 * time_excess)

                if self._act_tolerance < 1.0:
                    self._act_tolerance = 1.0

                if self._act_tolerance > 2.0:
                    self._act_tolerance = 2.0

            if act.max_duration is not None:
                if step_running_time >= act.max_duration * self._act_tolerance:
                    await self.solve_act(act=act)
                    return
                else:
                    for hint in await act.get_hints():
                        if (hint.get("activation_time") is not None
                                and step_running_time >= hint.get("activation_time") * self._act_tolerance):
                            if await act.optimize_assistance(hint_id=hint.get("_id"), callback=self.run_hint) == StatusCode.SUCCESS:
                                await self.run_hint(act=act, hint=hint)
        except Exception as e:
            logger.error(str(e))
