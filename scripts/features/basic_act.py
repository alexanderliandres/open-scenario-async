from utils.scenario_basic import ScenarioBasic
import datetime
import time
import asyncio
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger

logger = setup_logger(__name__)

class BasicAct(ScenarioBasic):
    """Base class for game acts/activities that can be activated, completed and tracked"""

    _hints_registry = {}
    _conditions_registry = {}
    _activation_actions = {}
    _completion_actions = {}

    def __init__(self, app=None, script=None, _id:str=None, description:str=None, title:str=None, element_uris:list=None,
                 sub_type="basic_act", score_level=None, difficulty=None, max_duration=0):
        """Initialize a basic act
        
        Args:
            app: Parent application instance
            script: Parent script instance  
            _id: Act identifier
            description: Act description
            title: Act title
            element_uris: List of relevant element URIs
            sub_type: Act subtype
            score_level: Score level
            difficulty: Difficulty level
            max_duration: Maximum duration in seconds
        """
        try:
            # Initialize state attributes
            self.title = title
            self.running = False
            self.percent = 0
            self.percent_reached = 0
            self.completed = False
            self.active = False
            self.extra_act = False
            self.duration = 0

            # Settings
            self.max_duration = max_duration
            self._score_level = score_level
            self._difficulty = difficulty

            # Tracking attributes
            self.hints = {}
            self.activation_date = None
            self.completion_date = None
            self._percent = 0
            self._percent_reached = 0
            self._last_progress = None
            self._last_given_hint = None
            self._script = script
            self._completion_actions = []
            self._activation_actions = []
            self.given_hints = []

            # Initialize parent class
            super().__init__(init_function=self._init, _id=_id, description=description, app=app, type="act", sub_type=sub_type, html="basic_act.html", img="clapperboard.png")

            # Track relevant elements
            self._relevant_elements = element_uris or []
            self._action_protocol = {
                "relevant_elements": {},
                "irrelevant_elements": {},
                "title": self.title,
            }

            # Register with app if provided (use sync version)
            if app is not None:
                app._add_object(obj=self, obj_type="act")
            

        except Exception as e:
            logger.error(f"Failed to initialize act: {str(e)}")
            
    async def _init(self):
        """Initialize act asynchronously"""
        # Add UI elements
        
        await self.add_state_indicator(_id="duration", title="duration", value=self.duration)

        await self.add_action(method=self.complete, title="complete", description="complete act", color="orange")
        await self.add_action(method=self.activate, title="activate", description="activate act", color="green")
        await self.add_action(method=self.deactivate, title="deactivate", description="deactivate act", color="red")
        await self.add_action(method=self.restore, title="restore", description="restore")

        # Register hints
        if self.__class__.__name__ in self._hints_registry:
            for action in self._hints_registry[self.__class__.__name__]:
                await self.add_hint(**action)

        self.init_completed = True
        
        await self.update()
        return StatusCode.SUCCESS

    async def get_live_db_data(self) -> dict:
        """Serialize act-specific fields to Parse."""
        result = await super().get_live_db_data()
        result["title"] = self.title
        result["percent"] = self.percent
        result["active"] = self.active
        result["completed"] = self.completed
        result["duration"] = self.duration
        result["hints"] = self.hints
        return result

    async def add_hint(self, _id=None, method=None, title="do something", description="", level=1, color="black", activation_time=None):
        """Add a hint to this act
        
        Args:
            _id: Hint identifier
            method: Hint method
            title: Hint title
            description: Hint description
            level: Hint level
            color: Hint color
            activation_time: Time when hint activates
        """
        try:
            if hasattr(self, method.__name__):
                if _id is None:
                    _id = method.__name__

                self.hints[_id] = {
                    "method_name": method.__name__,
                    "title": title,
                    "description": description,
                    "level": level,
                    "color": color,
                    "activation_time": activation_time
                }
        except Exception as e:
            logger.error(f"Failed to add hint: {str(e)}")

    async def get_hints(self):
        """Get all registered hints for this act class"""
        return self._hints_registry[self.__class__.__name__]

    @staticmethod
    def condition_method(percent=0):
        """Decorator for condition methods that update act progress.

        The decorated method should return StatusCode.SUCCESS when its condition
        is met, StatusCode.FAILURE otherwise. Both sync and async methods are
        supported.

        Args:
            percent: Progress percentage to set when condition is met
        """
        def wrapper(func):
            class_name = func.__qualname__.split(".")[0]
            if class_name not in BasicAct._conditions_registry:
                BasicAct._conditions_registry[class_name] = []

            BasicAct._conditions_registry[class_name].append(func)

            async def wrapper_2(self, *args, **kwargs):
                if isinstance(percent, int):
                    if asyncio.iscoroutinefunction(func):
                        result = await func(self, *args, **kwargs)
                    else:
                        result = func(self, *args, **kwargs)

                    if result == StatusCode.SUCCESS:
                        self._percent = percent
                        self._last_progress = datetime.datetime.now()
                        if self._percent > self._percent_reached:
                            self._percent_reached = self._percent

                        await self.update()

                        if self._percent == 100:
                            await self.complete()

                        return StatusCode.SUCCESS

                return StatusCode.ERROR

            return wrapper_2

        return wrapper

    @staticmethod
    async def hint(level=1, _id="hint", title=None, description=None, activation_time=None):
        """Decorator for hint methods
        
        Args:
            level: Hint level
            _id: Hint identifier
            title: Hint title
            description: Hint description
            activation_time: Time when hint activates
        """
        async def wrapper(func):
            class_name = func.__qualname__.split(".")[0]
            if class_name not in BasicAct._hints_registry:
                BasicAct._hints_registry[class_name] = []

            BasicAct._hints_registry[class_name].append({
                "method": func,
                "_id": _id,
                "title": title,
                "description": description,
                "level": level,
                "activation_time": activation_time
            })

            async def wrapper_2(self, *args, **kwargs):
                func(self, *args, **kwargs)
                hint = {
                    "level": level,
                    "id": _id,
                    "title": title,
                    "description": description,
                    "time": self.duration
                }
                self._last_given_hint = datetime.datetime.now()
                if hint not in self.given_hints:
                    self.given_hints.append(hint)
                await self.update()
                return StatusCode.SUCCESS

            return await wrapper_2

        return await wrapper

    async def handle_notification(self, subject=None, obj_data=None):
        """Handle notifications from other objects
        
        Args:
            action: Notification action
            obj_data: Object data dictionary
        """
        try:
            if await self.is_active() and obj_data.get("type") == "element":
                uri = obj_data.get("uri")
                now = datetime.datetime.now()

                if uri in self._relevant_elements:
                    if uri not in self._action_protocol["relevant_elements"]:
                        self._action_protocol["relevant_elements"][uri] = {
                            "usage_count": 0,
                            "last_usage": None
                        }
                    
                    self._action_protocol["relevant_elements"][uri]["last_usage"] = now
                    self._action_protocol["relevant_elements"][uri]["usage_count"] += 1

                else:
                    if uri not in self._action_protocol["irrelevant_elements"]:
                        self._action_protocol["irrelevant_elements"][uri] = {
                            "usage_count": 0,
                            "last_usage": None
                        }
                    
                    self._action_protocol["irrelevant_elements"][uri]["last_usage"] = now
                    self._action_protocol["irrelevant_elements"][uri]["usage_count"] += 1

                await self.check(action=subject, obj_data=obj_data)
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to process notification: {str(e)}")
            return StatusCode.ERROR

    async def perform_completion_actions(self, force=False):
        """Perform registered completion actions
        
        Args:
            force: Force execution regardless of default settings
        """
        try:
            class_name = self.__class__.__name__
            if class_name in BasicAct._completion_actions:
                for completion_action in BasicAct._completion_actions[class_name]:
                    if force or completion_action[1]:
                        func = getattr(self, completion_action[0])
                        if asyncio.iscoroutinefunction(func):
                            await func()
                        else:
                            func()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to perform completion actions: {str(e)}")
            return StatusCode.ERROR

    async def get_action_protocol(self):
        """Get the action tracking protocol"""
        return self._action_protocol

    @staticmethod
    def completion_action(force_default=True):
        """Decorator for completion actions.

        Registers the decorated method to be called automatically when the act
        completes via perform_completion_actions(). Both sync and async methods
        are supported.

        Args:
            force_default: Execute by default without forcing
        """
        def wrapper(func):
            class_name = func.__qualname__.split(".")[0]
            func_name = func.__qualname__.split(".")[-1]
            if class_name not in BasicAct._completion_actions:
                BasicAct._completion_actions[class_name] = []

            BasicAct._completion_actions[class_name].append((func_name, force_default))

            async def wrapper_2(*args, **kwargs):
                if asyncio.iscoroutinefunction(func):
                    return await func(*args, **kwargs)
                else:
                    return func(*args, **kwargs)

            return wrapper_2

        return wrapper

    @staticmethod
    async def activation_action(force_default=True):
        """Decorator for activation actions
        
        Args:
            force_default: Execute by default without forcing
        """
        def wrapper(func):
            class_name = func.__qualname__.split(".")[0]
            func_name = func.__qualname__.split(".")[-1]
            if class_name not in BasicAct._activation_actions:
                BasicAct._activation_actions[class_name] = []

            BasicAct._activation_actions[class_name].append((func_name, force_default))

            def wrapper_2(*args, **kwargs):
                if asyncio.iscoroutinefunction(func):
                    return func(*args, **kwargs)
                else:
                    return func(*args, **kwargs)

            return wrapper_2

        return wrapper

    async def add_act_action(self, action=None, force_default=True, action_type="activation"):
        """Add an action to be executed on activation/completion
        
        Args:
            action: Action method
            force_default: Execute by default without forcing
            action_type: Type of action ("activation" or "completion")
        """
        try:
            if action is not None:
                class_name = action.__qualname__.split(".")[0]
                func_name = action.__qualname__.split(".")[-1]
                
                if action_type == "activation":
                    if class_name not in BasicAct._activation_actions:
                        BasicAct._activation_actions[class_name] = []
                    BasicAct._activation_actions[class_name].append((func_name, force_default))
                    
                elif action_type == "completion":
                    if class_name not in BasicAct._completion_actions:
                        BasicAct._completion_actions[class_name] = []
                    BasicAct._completion_actions[class_name].append((func_name, force_default))

            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to add act action: {str(e)}")
            return StatusCode.ERROR

    async def perform_activation_actions(self, force=False):
        """Perform registered activation actions
        
        Args:
            force: Force execution regardless of default settings
        """
        try:
            class_name = self.__class__.__name__
            if class_name in BasicAct._activation_actions:
                for activation_action in BasicAct._activation_actions[class_name]:
                    if force or activation_action[1]:
                        func = getattr(self, activation_action[0])
                        if asyncio.iscoroutinefunction(func):
                            await func()
                        else:
                            func()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to perform activation actions: {str(e)}")
            return StatusCode.ERROR

    async def optimize_assistance(self, hint_id=None, callback=None):
        """Optimize hint timing and delivery
        
        Args:
            hint_id: Hint identifier
            callback: Callback function
        """
        try:
            logger.info("Optimizing hint delivery")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to optimize assistance: {str(e)}")
            return StatusCode.ERROR

    async def optimize_completion(self, act_running_time=None):
        """Optimize automatic completion behavior
        
        Args:
            act_running_time: Time act has been running
        """
        try:
            logger.info("Optimizing completion behavior")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to optimize completion: {str(e)}")
            return StatusCode.ERROR

    async def complete(self, log=False):
        """Complete this act
        
        Args:
            log: Log completion in hints
        """
        try:
            if log:
                self.given_hints.append({
                    "level": "solved",
                    "id": f"{self.id}_completed",
                    "title": "act solved",
                    "description": "act solved by assistant"
                })

            self.completed = True
            await self.deactivate()

            await self.notify(subject="completed")

            self.completion_date = datetime.datetime.now()

            self._action_protocol["completed"] = self.completion_date
            if self.activation_date is not None:
                self._action_protocol["duration"] = (
                    self.completion_date - self.activation_date
                ).total_seconds() / 60

            await self.update()
            await self.perform_completion_actions()

        except Exception as e:
            logger.error(f"Failed to complete act: {str(e)}")

    async def activate(self):
        """Activate this act"""
        try:
            if not self.active:
                logger.info(f"Activating act: {self.id}")
                self.activation_date = datetime.datetime.now()
                self.active = True
                self.state = "activated"
                await self.update()

                await self.notify(subject="activated")

                if self._script is not None:
                    await self._script.update()

                self._create_task(self.run(), return_result=False)
                self._action_protocol["activated"] = self.activation_date

                await self.perform_activation_actions()
            
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to activate act: {str(e)}")
            return StatusCode.ERROR

    async def is_extra_act(self):
        """Check if this is an extra/bonus act"""
        return self.extra_act

    async def is_completed(self):
        """Check if act is completed"""
        return self.completed

    async def is_active(self):
        """Check if act is active"""
        return self.active

    async def is_running(self):
        """Check if act is running"""
        return self.running

    async def check(self, action=None, obj_data=None):
        """Check conditions when receiving notifications
        
        Args:
            action: Notification action
            obj_data: Object data dictionary
        """
        if await self.is_active() and not await self.is_completed():
            if self.__class__.__name__ in self._conditions_registry:
                for condition in self._conditions_registry[self.__class__.__name__]:
                    if hasattr(self, condition.__name__):
                        func = getattr(self, condition.__name__)
                        if asyncio.iscoroutinefunction(func):
                            await func(action=action, obj_data=obj_data)
                        else:
                            func(action=action, obj_data=obj_data)

    
    async def run(self):
        """Run the act's main loop"""
        try:
            sleep_time = 5

            self.running = True
            await self.update()

            while self.running:
                await self.update()
                factor = 4 if self._script.debug_mode else 1
                self.duration += sleep_time * factor
                await asyncio.sleep(sleep_time)

        except Exception as e:
            logger.error(f"Failed to run act: {str(e)}")

    async def stop(self):
        """Stop the act"""
        try:
            self.running = False
            await self.update()
        except Exception as e:
            logger.error(f"Failed to stop act: {str(e)}")

    async def deactivate(self):
        """Deactivate the act"""
        try:
            self.active = False
            self.state = "deactivated"
            await self.update()
            if self._script is not None:
                await self._script.update()

            self.running = False

            self._action_protocol["deactivated"] = datetime.datetime.now()

            #await self.notify(subject="deactivated")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to deactivate act: {str(e)}")
            return StatusCode.ERROR

    async def update(self):
        """Update act state"""
        try:
            if self._percent is not None:
                if self._percent_reached < self._percent:
                    self._percent_reached = self._percent

            self.percent = self._percent
            self.percent_reached = self._percent_reached
            if "duration" in self.state_indicators:
                await self.update_state_indicator(
                    _id="duration",
                    value=f"{self.duration/60.0:.1f} min"
                )
            return await super().update()
        except Exception as e:
            logger.error(f"Failed to update act: {str(e)}")
            return StatusCode.ERROR

    async def restore(self):
        """Restore act to initial state"""
        try:
            self.running = False
            self.completion_date = None
            self.activation_date = None
            self.given_hints = []

            self._action_protocol = {
                "relevant_elements": {},
                "irrelevant_elements": {},
                "hints": [],
                "title": self.title,
            }
            
            self.active = False
            self.completed = False
            self._percent = 0
            self._percent_reached = 0
            self._last_progress = None
            self._last_given_hint = None
            self.duration = 0
            self.state = "restored"
            await self.update()
            await self.notify(subject="confirm restore")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to restore act: {str(e)}")
            return StatusCode.ERROR

    async def last_assistance_given(self, sec=30):
        """Check if assistance was given within timeframe
        
        Args:
            sec: Number of seconds to check
        """
        try:
            if self._last_given_hint is not None:
                return (datetime.datetime.now() - self._last_given_hint).total_seconds() < sec
            return False
        except Exception as e:
            logger.error(f"Failed to check last assistance: {str(e)}")
            return False

    async def last_progress_made(self, sec=30):
        """Check if progress was made within timeframe
        
        Args:
            sec: Number of seconds to check
        """
        try:
            if self._last_progress is not None:
                return (datetime.datetime.now() - self._last_progress).total_seconds() < sec
            return False
        except Exception as e:
            logger.error(f"Failed to check last progress: {str(e)}")
            return False