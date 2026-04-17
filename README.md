# SCENARIO Framework

## Overview

SCENARIO is an async Python framework for creating, managing, and orchestrating runtime objects that interact via a dependency graph. It manages object lifecycle (init, run, destroy), inter-object communication (notifications/subscriptions), state, and persistence.

The primary use case is escape room control systems, but the framework is general-purpose.

Objects are hosted inside a `ScenarioApp` that manages the asyncio event loop, an object registry, and built-in middleware. Every object gets a URI (`<id>@<ip>:<port>`) used for subscriptions and cross-object calls.

---

## Core Concepts

### Object Types

| Type | Description |
|------|-------------|
| **Elements** | Domain objects representing physical or logical entities (`BasicElement`, `RoomElement`, `EmailSender`) |
| **Components** | Reusable session and state building blocks composed into elements (`Session`, `WebAppSession`) |
| **Interfaces** | Thin wrappers that bind protocol endpoints to app objects. Always created via `Middleware.create_interface()` |
| **Middleware** | Server and gateway layer — REST API, WebSocket, MongoDB, Parse |
| **Scripts** | High-level orchestration of elements and acts |
| **Acts** | Discrete steps within a script, tracking progress and completion |
| **Subjects** | Person/user representations (`BasicPerson`) |

### Object URI

Every object gets a URI in the format `<id>@<ip>:<port>`. URIs are used for subscriptions and remote method calls via `ScenarioObject`.

### Lifecycle

All objects follow the same lifecycle managed by `ScenarioBasic`:

1. `__init__` — synchronous setup, registers with app
2. `_init` — async initialisation, called via `run_init()`
3. `run` — optional main loop
4. `destroy` — cleanup and deregistration

### Notifications and Subscriptions

Objects communicate by subscribing to each other:

```python
await source_object.subscribe(obj_uri=await subscriber.get_uri())
```

When a state change occurs, the source calls:

```python
await self.notify(subject="state changed")
```

The subscriber receives:

```python
async def handle_notification(self, subject: str, obj_data: dict) -> int:
    ...
```

### Status Codes

All methods that can fail return `StatusCode.SUCCESS` (1000) or `StatusCode.FAILURE` (500) from `utils/features/status_codes.py`.

---

## Architecture

### Directory Structure

```
scenario_async/
├── main.py                        # Entry point — wires app, middleware, interfaces, scripts
├── run_tests.py                   # Test runner
├── requirements.txt
├── utils/
│   ├── scenario_basic.py          # ScenarioBasic base class
│   ├── scenario_app.py            # ScenarioApp runtime host
│   ├── scenario_object.py         # Proxy for local and remote object calls
│   ├── scenario_watchdog.py       # Health monitoring
│   ├── socket_communication.py    # Socket helpers
│   └── features/
│       ├── status_codes.py        # StatusCode constants
│       ├── logger.py              # setup_logger()
│       └── data_conversion.py
├── middleware/
│   ├── basic_middleware.py        # Base middleware class
│   ├── rest_api_server.py         # FastAPI REST server
│   ├── socket_server.py           # WebSocket server
│   ├── mongodb_gateway.py         # MongoDB client
│   └── parse_gateway.py           # Parse Server client (live DB)
├── interfaces/
│   ├── basic_interface.py         # Base interface class
│   ├── analog_input.py            # Analog input interface
│   ├── digital_input.py           # Digital input interface
│   ├── digital_output.py          # Digital output interface
│   ├── rest_api_interface.py      # REST route binding
│   ├── socket_interface.py        # WebSocket binding
│   └── pcb_interface.py           # PCB hardware binding
├── elements/
│   ├── basic_element.py
│   ├── room_element.py
│   └── email_sender.py
├── components/
│   ├── basic_component.py
│   ├── session.py
│   └── web_app_session.py
├── scripts/
│   ├── basic_script.py
│   ├── escape_room_script.py
│   ├── web_app_script.py
│   └── features/
│       ├── basic_act.py
│       ├── basic_group.py
│       └── assistant.py           # Automated hint assistant
├── subjects/
│   ├── basic_subject.py
│   └── basic_person.py
├── applications/                  # Higher-level app compositions
├── configs/                       # Environment and scenario configuration files
├── examples/
│   ├── custom_elements/           # Example element classes (Door, Light, Doorbell)
│   ├── custom_scripts/            # Example script compositions
│   ├── email_sender_example.py
│   └── socket_middleware_demo.py
├── docker/
│   ├── Dockerfile
│   └── portfolito_requirements.txt
└── tests/
```

### Data Flow

```
ScenarioApp starts middleware
  → interfaces register on middleware
  → objects subscribe to each other by URI
  → state changes trigger notify()
  → subscribers receive handle_notification()
```

---

## Usage Examples

### Creating a Custom Element

```python
from elements.basic_element import BasicElement
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger

logger = setup_logger(__name__)

class Door(BasicElement):
    instances = []

    def __init__(self, app=None, _id=None, description=None, title=None):
        self.instances.append(self)
        super().__init__(app=app, _id=_id, description=description,
                         title=title, sub_type="door")

    async def _init(self) -> int:
        result = await super()._init()
        if result != StatusCode.SUCCESS:
            return result
        await self.add_state_indicator(_id="door_state", value=self.state, title="Door State")
        await self.add_action(method=self.open, title="Open", color="positive")
        await self.add_action(method=self.close, title="Close", color="negative")
        return StatusCode.SUCCESS

    async def open(self) -> int:
        try:
            self.state = "open"
            await self.update()
            await self.notify(subject="door opened")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE

    async def close(self) -> int:
        try:
            self.state = "closed"
            await self.update()
            await self.notify(subject="door closed")
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"{self.id}: {str(e)}")
            return StatusCode.FAILURE
```

### Creating a Script with Acts

```python
from scripts.basic_script import BasicScript
from scripts.features.basic_act import BasicAct
from utils.features.status_codes import StatusCode

class ExampleAct(BasicAct):

    def __init__(self, app=None, script=None, door=None):
        self._door = door
        super().__init__(app=app, script=script, _id="example_act", title="Example Act")

    @BasicAct.condition_method(percent=100)
    async def door_opened(self, **_) -> int:
        if self._door is not None and self._door.state == "open":
            return StatusCode.SUCCESS
        return StatusCode.FAILURE

    @BasicAct.completion_action()
    async def on_complete(self) -> int:
        # called automatically when percent reaches 100
        return StatusCode.SUCCESS


class ExampleScript(BasicScript):

    def __init__(self, app=None):
        self.door = Door(app=app, _id="door")
        self.act = ExampleAct(app=app, door=self.door)
        super().__init__(app=app, _id="example_script", title="Example Script")

    async def _init(self) -> int:
        for obj, obj_type in [(self.door, "element"), (self.act, "act")]:
            uri = await obj.get_uri()
            if uri not in self._obj_container[obj_type]:
                await self.add_object(obj=obj, obj_type=obj_type)
            if not await obj.is_initiated():
                await obj.run_init(timeout=5)
        return await super()._init()
```

---

## Development Rules

- **Async first** — all public methods must be `async`. Use `await` for all framework calls.
- **Return StatusCode** — methods that can fail return `StatusCode.SUCCESS` or `StatusCode.FAILURE`, not booleans.
- **Logging** — use `setup_logger(__name__)` at module level. Never use `print()`.
- **Error handling** — wrap method bodies in `try/except`, log with `logger.error(str(e))`, return `StatusCode.FAILURE`.
- **Private attributes** — prefix internal attributes with `_`.
- **Interfaces via Middleware** — never instantiate interfaces directly; use `Middleware.create_interface()`.
- **File placement** — elements → `elements/`, middleware → `middleware/`, interfaces → `interfaces/`, components → `components/`.

---

## REST API & Interface Architectural Rules

1. **Interfaces and Middleware must share the same app and endpoint.**
2. **Interfaces must be created via `Middleware.create_interface()`**, not instantiated directly.
3. **Interfaces classify as input or output** based on their `sub_type` (containing `"input"` or `"output"`). `BasicMiddleware.get_input()` and `get_output()` retrieve them by id.

---

## Getting Started

1. Install dependencies: `pip install -r requirements.txt`
2. Extend `BasicElement` or `BasicScript` to create your own objects
3. Wire objects together via subscriptions in `_init()`
4. Run your scenario via `ScenarioApp`

---

## UI

The SCENARIO framework does not include a UI. A separate UI project is available that connects to the framework's WebSocket and REST API middleware.

---

## License

MIT License

Copyright (c) 2026 Alexander Liandres

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
