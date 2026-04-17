import datetime, time, copy, os, asyncio
from scripts.features.basic_group import BasicGroup
from utils.scenario_basic import ScenarioBasic
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from typing import Dict, Any

logger = setup_logger(__name__)

class BasicScript(ScenarioBasic):
    """Basic script class for managing script execution and objects"""

    def __init__(self, _id=None, description:str=None, app=None, title:str=None, assistant=None, 
                 analyzer=None, elements:dict={}, acts:dict={}):
        """Initialize the BasicScript
        
        Args:
            _id: Script identifier
            description: Script description 
            app: Parent application instance
            title: Script title
            assistant: Assistant instance
            analyzer: Analyzer instance
            elements: Dictionary of elements
            acts: Dictionary of acts
        """
        try:
            # Timing attributes
            self.start_time = None
            self.end_time = None
            self.active = True
            self._percent = 0
            self.percent = 0
            
            self.languages = {"en": "English"}
            self.lang = "en"
            self.playtime = 0

            # Debug settings
            self.debug_mode = False
            self.mode = "debug" if self.debug_mode else "live"

            # Object containers
            self._obj_container = {
                "element": elements,
                "act": acts,
                "subject": {},
                "predicate": {},
                "group": {},
            }

            # Convenience references
            self._elements = self._obj_container["element"]
            self._acts = self._obj_container["act"] 
            self._groups = self._obj_container["group"]
            self.groups = {}
            self.acts = {}
            self.notes = {}

            # Assistant and analyzer
            self._analyzer = analyzer
            self._assistant = assistant
            self.assistant = None

            self.title = title

            self.state = "initiating"
            # Initialize parent class
            super().__init__(init_function=self._init, _id=_id, description=description, app=app, 
                             type="script", sub_type="basic_script", html="basic_script.html")
            
            # Register with app if provided
            if self.app is not None:
                self.app._add_object(obj=self, obj_type="script")
        except Exception as e:
            logger.error(f"Failed to initialize BasicScript: {str(e)}")

    async def _init(self):
        """Initialize script objects and verify dependencies"""
        try:
            if self.state in ["restored", "initiated", "finished", None]:
                self.state = "initiating"
                #self.update()

            # Initialize elements and acts
            for obj_type in ["element", "act"]:
                all_initiated = True
                for obj in self._obj_container[obj_type].values():
                    if (await obj.subscribe(obj_uri=self.uri) != StatusCode.SUCCESS or not await obj.is_initiated()):
                        self.add_note(
                            _id=f"missing_object_{obj.uri}", 
                            title=f"{obj.id} missing",
                            description=obj.uri, 
                            note_type="warning"
                        )
                        all_initiated = False
                    else:
                        await self.remove_note(note_type="warning", _id=f"missing_object_{obj.uri}")

                if not all_initiated:
                    return StatusCode.ERROR

            # Initialize assistant if present
            if self._assistant is not None:
                if self._assistant.subscribe(obj_uri=self.uri) != StatusCode.SUCCESS:
                    return StatusCode.ERROR

            await self.add_action(method=self.run, title="Run", description="Start the script", color="positive")
            await self.add_action(method=self.stop, title="Stop", description="Stop the script", color="negative")
            await self.add_action(method=self.restore, title="Restore", description="Restore all script objects", color="orange")

            if self.state == "initiating":
                self.state = "initiated"
            self.init_completed = True
            await self.update()
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to initialize script: {str(e)}")
            self.init_completed = False
            return StatusCode.ERROR

    async def handle_notification(self, subject=None, obj_data=None):
        """Handle notifications from script objects
        
        Args:
            action: Notification action
            obj_data: Object data dictionary
        """
        try:
            obj_type = obj_data.get("type")
            obj_uri = obj_data.get("uri")

            if obj_type == "act":
                if self._assistant is not None:
                    if subject == "completed":
                        self._assistant.remove_notes()

            if obj_type in ["element", "act", "assistant"]:
                if await self.is_script_element(element_uri=obj_uri):
                    self._obj_container["element"][obj_uri].data = obj_data

                if subject == "confirm restore":
                    unrestored_id = f"{obj_uri}_unrestored"
                    if await self.note_exists(note_type="unrestored_object", _id=unrestored_id):
                        await self.remove_note(note_type="unrestored_object", _id=unrestored_id)

                    if not await self.note_exists(note_type="unrestored_object") and self.state == "restoring":
                        self.state = "restored"
                        await self.update()

                for act in self._acts.values():
                    await act.handle_notification(subject=subject, obj_data=obj_data)

        except Exception as e:
            logger.error(f"Failed to process notification: {str(e)}")

    async def get_live_db_data(self) -> Dict[str, Any]:
        """Get data attributes for Parse."""
        result = await super().get_live_db_data()
        
        result["title"] = self.title
        result["active"] = self.active
        result["languages"] = self.languages
        result["lang"] = self.lang
        result["init_result"] = self._init_result
        result["playtime"] = self.playtime
        result["start_time"] = str(self.start_time)
        result["end_time"] = str(self.end_time)
        result["debug_mode"] = self.debug_mode
        result["mode"] = self.mode
        result["notes"] = self.notes
        
        if self.assistant is not None:
            result["assistant"] = self.assistant.get_parse_data()
            
        result["groups"] = list(self._obj_container["group"].keys())
        result["elements"] = list(self._obj_container["element"].keys())

        result["acts"] = list(self._obj_container["act"].keys())
        result["active_acts"] = list(map(lambda x: x.uri, await self.get_active_acts()))
        result["completed_acts"] = list(map(lambda x: x.uri, await self.get_completed_acts()))
        
         
        return result
    
    async def update(self, groups=False):
        """Update script state and optionally groups
        
        Args:
            groups: Whether to update groups as well
            
        Returns:
            Status code
        """
        try:
            if self._assistant is not None:
                self.assistant = self._assistant.update()

            if self._percent is not None:
                rest = (self._percent % 5)
                self.percent = (self._percent - rest if rest < 2.5 else self._percent + 5 - rest)

            return await super().update()
        except Exception as e:
            logger.error(f"Failed to update script: {str(e)}")
            return StatusCode.ERROR


    async def add_object(self, obj=None, obj_type=None):
        """Add an object to the script
        
        Args:
            obj: Object to add
            obj_type: Type of object
            
        Returns:
            Status code
        """
        try:
            if obj is not None and obj_type is not None:
                if obj_type not in self._obj_container:
                    self._obj_container[obj_type] = {}

                self._obj_container[obj_type][await obj.get_uri()] = obj
                await self.update()

                if obj_type in ["element", "act"]:
                    while await obj.subscribe(obj_uri=self.uri) != StatusCode.SUCCESS:
                        
                        await self.add_note(_id=obj.uri, 
                                title=f"{obj.id} missing",
                                description=obj.uri, 
                                note_type="warning")
                        
                        await asyncio.sleep(5)
                    
                    while not isinstance(await obj.get_data(), dict):
                        await asyncio.sleep(5)

                    await self.remove_note(_id=obj.uri, note_type="warning")
                    await self.update()

            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to add object: {str(e)}")
            return StatusCode.ERROR

    async def remove_object(self, uri=None, obj_type=None):
        """Remove an object from the script
        
        Args:
            uri: Object URI
            obj_type: Object type
            
        Returns:
            Status code
        """
        try:
            await self.remove_note(_id=uri, note_type="warning")
            
            if uri is not None and obj_type is not None:
                if obj_type in self._obj_container and uri in self._obj_container[obj_type]:
                    
                    # if obj.subscribe in self._init_functions:
                    #     self._init_functions.remove(obj.subscribe)

                    del self._obj_container[obj_type][uri]

            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to remove object: {str(e)}")
            return StatusCode.ERROR

    async def get_obj(self, uri=None, obj_type=None):
        """Get an object by URI and type
        
        Args:
            uri: Object URI
            obj_type: Object type
            
        Returns:
            Object instance or None/error code
        """
        try:
            if uri is not None:
                if obj_type is not None:
                    if obj_type in self._obj_container and uri in self._obj_container[obj_type]:
                        return self._obj_container[obj_type][uri]
                else:
                    for container in self._obj_container.values():
                        if uri in container:
                            return container[uri]

                    if uri == self.id:
                        return self
                        
            return None

        except Exception as e:
            logger.error(f"Failed to get object: {str(e)}")
            return StatusCode.ERROR

    async def get_extended_data(self):
        """Get extended script data including groups and acts
        
        Returns:
            Dictionary of script data or error code
        """
        try:
            data = await self.to_dict()
            
            data["groups"] = {
                key: value.get_data() 
                for key, value in self._groups.items()
            }
            
            data["acts"] = {
                value.id: value.get_data()
                for value in self._acts.values() 
            }

            return data

        except Exception as e:
            logger.error(f"Failed to get extended data: {str(e)}")
            return StatusCode.ERROR

    async def add_note(self, _id=None, title=None, description=None, parameters=None, note_type=None):
        """Add a note to the script
        
        Args:
            _id: Note ID
            title: Note title
            description: Note description
            parameters: Note parameters
            note_type: Type of note
            
        Returns:
            Status code
        """
        try:
            if note_type not in self.notes:
                self.notes[note_type] = {}
                
            if _id not in self.notes[note_type]:
                self.notes[note_type][_id] = {
                    "title": title,
                    "description": description,
                    "parameters": parameters
                }
                await self.update()
                
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to add note: {str(e)}")
            return StatusCode.ERROR

    async def remove_note(self, _id=None, note_type=None):
        """Remove a note from the script
        
        Args:
            _id: Note ID
            note_type: Note type
            
        Returns:
            Status code
        """
        try:
            if await self.note_exists(note_type=note_type, _id=_id):
                del self.notes[note_type][_id]
                if len(self.notes[note_type]) < 1:
                    del self.notes[note_type]
                await self.update()
                
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to remove note: {str(e)}")
            return StatusCode.ERROR

    async def note_exists(self, note_type=None, _id=None):
        """Check if a note exists
        
        Args:
            note_type: Note type
            _id: Note ID
            
        Returns:
            Boolean indicating if note exists
        """
        if _id is not None:
            return note_type in self.notes and _id in self.notes[note_type]
        return note_type in self.notes

    async def set_debug_mode(self, debug_mode=False):
        """Set script debug mode
        
        Args:
            debug_mode: Boolean debug mode flag
            
        Returns:
            Status code
        """
        try:
            logger.info(f"SET DEBUG MODE {debug_mode}")
            self.debug_mode = debug_mode
            
            if self.debug_mode:
                self.mode = "debug"
                await self.add_note(_id="debug_mode", 
                            note_type="warning",
                            title="DEBUG MODE ON")
            else:
                self.mode = "live"
                await self.remove_note(_id="debug_mode", 
                               note_type="warning")

            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to set debug mode: {str(e)}")
            return StatusCode.ERROR

    async def create_group(self, group_id=None, title=None):
        """Create a new group
        
        Args:
            group_id: Group ID
            title: Group title
            
        Returns:
            Status code
        """
        try:
            if group_id is not None and title is not None:
                await self.add_object(
                    obj=BasicGroup(app=self.app, 
                                 _id=group_id,
                                 title=title,
                                 script=self),
                    obj_type="group"
                )
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to create group: {str(e)}")
            return StatusCode.ERROR

    async def add_element_to_group(self, element=None, group_uri=None, hidden=False):
        """Add an element to a group
        
        Args:
            element: Element to add
            group_uri: Group URI
            hidden: Boolean indicating if element should be hidden
            
        Returns:
            Status code
        """
        try:
            while not isinstance(await element.get_data(), dict):
                time.sleep(5)

            await self._obj_container["group"][group_uri].add_element(
                element=element,
                hidden=hidden
            )
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to add element to group: {str(e)}")
            return StatusCode.ERROR

    async def remove_element_from_group(self, element=None, group_uri=None):
        """Remove an element from a group
        
        Args:
            element: Element to remove
            group_uri: Group URI
            
        Returns:
            Status code
        """
        try:
            await self._obj_container["group"][group_uri].remove_element(element)
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to remove element from group: {str(e)}")
            return StatusCode.ERROR

    async def restore_obj(self, obj):
        """Restore an object
        
        Args:
            obj: Object to restore
            
        Returns:
            Status code
        """
        try:
            logger.info(f"RESTORING: {obj.id}")

            if self.state != "restoring":
                self.state = "restoring"
                await self.update()

            unrestored_id = f"{obj.uri}_unrestored"
            await self.add_note(
                note_type="unrestored_object",
                _id=unrestored_id,
                title=obj.get_data().get("title"),
                description="This object is about to be restored. The script is waiting for confirmation."
            )

            while (await self.note_exists(note_type="unrestored_object", _id=unrestored_id) and 
                   self.state == "restoring"):
                logger.info(f"RESTORING: {obj.uri}")
                await obj.restore()
                await self.update()
                await asyncio.sleep(3)

            if "unrestored_object" not in self.notes:
                self.state = "restored"

            await self.update()
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to restore object: {str(e)}")
            return StatusCode.ERROR

    async def restore(self):
        """Restore all script objects"""
        try:
            self.state = ("restoring" if (len(self._elements) + len(self._acts)) > 0 
                         else "restored")
            self.start_time = None
            self.end_time = None
            await self.update()

            # Restore acts
            for act in self._acts.values():
                try:
                    await self.restore_obj(act)
                except Exception as e:
                    logger.error(f"{act.id} - RESTORE ERROR: {str(e)}")

            # Restore elements
            try:
                await asyncio.gather(*[self.restore_obj(element) for element in self._obj_container["element"].values()])
            except Exception as e:
                logger.error(f"Failed to restore elements: {str(e)}")

            # Restore assistant
            if self._assistant is not None:
                try:
                    await self.restore_obj(self._assistant)
                except Exception as e:
                    logger.error(f"{self._assistant.id} - RESTORE ERROR: {str(e)}")

            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to restore script: {str(e)}")
            return StatusCode.ERROR

    async def run(self):
        """Run the script"""
        try:
            self.start_time = datetime.datetime.now()
            self.state = "running"
            await self.update()

            if self._assistant is not None:
                await self._assistant.run()

            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to run script: {str(e)}")
            return StatusCode.ERROR

    async def stop(self):
        """Stop the script"""
        try:
            self.state = "stopped"
            self.end_time = datetime.datetime.now()
            await self.update()
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to stop script: {str(e)}")
            return StatusCode.ERROR

    async def upload_protocol_data(self) -> int:
        """Upload assistant protocol data to the live database."""
        try:
            if self._assistant is None:
                return StatusCode.SUCCESS
            live_db = await self.app.get_live_db_gateway()
            if live_db is None:
                return StatusCode.SUCCESS
            protocol_data = await self._assistant.get_protocol_data()
            await live_db.update_live_db_data(data={"protocol": protocol_data, "uri": self.uri})
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to upload protocol data: {str(e)}")
            return StatusCode.ERROR

    async def finish(self):
        """Finish the script"""
        try:
            self.state = "finished" 
            self.end_time = datetime.datetime.now()
            await self.update()
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to finish script: {str(e)}")
            return StatusCode.ERROR

    async def pause(self):
        """Pause the script"""
        try:
            self.state = "paused"
            await self.update()
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to pause script: {str(e)}")
            return StatusCode.ERROR

    async def resume(self):
        """Resume the script"""
        try:
            self.state = "running"
            await self.update()
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to resume script: {str(e)}")
            return StatusCode.ERROR

    async def get_elements(self):
        """Get script elements"""
        return self._elements

    async def get_acts(self):
        """Get script acts"""
        return self._acts

    async def save_logs(self):
        """Save script logs"""
        try:
            date = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            logs_path = os.path.join(
                self.app.get_settings().get("logs_copy_path"),
                date
            )

            for remote_app in self.app.get_remote_apps().values():
                remote_app.get("obj").save_logs(path=logs_path)

            self.app.save_logs(path=logs_path)
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to save logs: {str(e)}")
            return StatusCode.ERROR

    async def get_active_acts(self):
        """Get list of active acts"""
        return [act for act in self._acts.values() if act.active]

    async def get_completed_acts(self):
        """Get list of completed acts"""
        return [act for act in self._acts.values() if act.completed]

    async def is_script_element(self, element_uri=None):
        """Check if element belongs to script
        
        Args:
            element_uri: Element URI to check
            
        Returns:
            Boolean or error code
        """
        try:
            return (element_uri is not None and 
                   element_uri in self._obj_container["element"])

        except Exception as e:
            logger.error(str(e))
            return StatusCode.ERROR
