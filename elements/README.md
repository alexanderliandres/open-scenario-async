# Elements

## Overview

Elements in the scenario_async framework are **script components** that serve as high-level abstractions of real or virtual objects that people can interact with. They act as orchestrators that contain and manage multiple components and applications, receiving notifications about events and coordinating responses within the script context.

## Core Concept

An element represents:
- **Real-world objects** - Physical devices, sensors, actuators, rooms, furniture
- **Virtual objects** - Software entities, game objects, abstract concepts
- **Interactive entities** - Objects that users can manipulate or interact with
- **Script components** - Building blocks that scripts use to create scenarios

## Element Architecture

### Notification System

Elements follow a **notification-based architecture** where:

1. **Elements notify scripts** - When significant events occur, elements notify their parent script
2. **Components notify elements** - Child components report state changes and events to their parent element
3. **Applications notify elements** - Sub-applications inform elements about operational changes

```
┌─────────────┐    ┌──────────────┐    ┌───────────────┐
│   Script    │◀───│   Element    │◀───│  Component    │
│             │    │              │◀───│  Application  │
└─────────────┘    └──────────────┘    └───────────────┘
     receives           manages              reports
   notifications       notifications         events
```

### Composition Structure

Elements are **composite entities** that contain:
- **Components** - Lower-level functional units (sensors, actuators, interfaces)
- **Applications** - Sub-applications that provide specific functionality
- **State Management** - Tracking of element state and status
- **Event Handling** - Processing of notifications from contained entities

## Element Types

### BasicElement (`basic_element.py`)

The BasicElement provides the **foundation** for all element implementations in the framework.

**Key Features:**
- **Component Management**: Manages a collection of child components
- **Application Integration**: Coordinates with sub-applications
- **State Tracking**: Maintains element state (active, busy, used)
- **Notification Routing**: Handles notifications from components and applications
- **Script Integration**: Provides interface for script interaction

**Architecture:**
```
BasicElement
├── Components Dictionary
│   ├── Sensor Components
│   ├── Actuator Components
│   └── Interface Components
├── Applications Dictionary
│   ├── Control Applications
│   ├── Processing Applications
│   └── Communication Applications
└── State Management
    ├── Active Status
    ├── Busy Status
    └── Usage Tracking
```

**Usage Example:**
```python
class LightElement(BasicElement):
    def __init__(self, **kwargs):
        super().__init__(
            _id="smart_light_001",
            description="Smart LED light with dimming",
            title="Living Room Light",
            sub_type="smart_light",
            **kwargs
        )
        
        # Add components
        self.add_component(
            led_controller=LEDController(brightness=100),
            motion_sensor=MotionSensor(sensitivity=75),
            wireless_interface=WiFiInterface(ssid="home_network")
        )
        
        # Add applications
        self.add_application(
            automation_app=LightAutomationApp(schedule=daily_schedule),
            energy_monitor=EnergyMonitoringApp(interval=60)
        )
```

**Notification Flow:**
1. **Motion sensor detects movement** → Notifies LightElement
2. **LightElement processes event** → Decides to turn on light
3. **LightElement notifies script** → Script logs the event
4. **LED controller changes brightness** → Notifies LightElement
5. **LightElement updates state** → Notifies script of state change

### RoomElement (`room_element.py`)

The RoomElement represents a **physical or virtual room** containing multiple interactive objects and systems.

**Key Features:**
- **Spatial Organization**: Manages objects within a defined space
- **Environmental Control**: Coordinates lighting, temperature, security
- **Occupancy Detection**: Tracks room occupancy and usage
- **Device Orchestration**: Manages multiple devices as a cohesive system

**Architecture:**
```
RoomElement
├── Environmental Systems
│   ├── Lighting Components
│   ├── Climate Control
│   └── Security Systems
├── Device Management
│   ├── Smart Devices
│   ├── Sensors
│   └── Actuators
└── Occupancy Tracking
    ├── Motion Detection
    ├── Presence Sensors
    └── Usage Analytics
```

**Usage Example:**
```python
living_room = RoomElement(
    _id="living_room",
    description="Main living area with smart home features",
    title="Living Room",
    room_type="living_space"
)

# The room manages multiple smart devices
living_room.add_device(smart_tv)
living_room.add_device(smart_lights)
living_room.add_device(thermostat)
living_room.add_device(security_camera)

# Room coordinates device interactions
# When someone enters → lights turn on, TV shows welcome, adjust temperature
```

### Gateway Elements

Gateway elements provide **external system integration** capabilities.

#### ParseGateway (`parse_gateway.py`)

Provides integration with **Parse Server** for cloud database operations.

**Key Features:**
- **Database Operations**: Create, read, update, delete operations
- **Cloud Synchronization**: Sync local data with Parse cloud
- **Authentication**: Handle user authentication and sessions
- **Real-time Updates**: Receive live updates from Parse server

**Usage Example:**
```python
parse_gateway = ParseGateway(
    _id="parse_db",
    server_url="https://api.parse.com/1/",
    app_id="your_app_id",
    app=scenario_app
)

# Save element data to cloud
await parse_gateway.save_object(
    class_name="SmartLight",
    object_data=light_element.to_dict()
)

# Query cloud data
lights = await parse_gateway.query_objects(
    class_name="SmartLight",
    filters={"room": "living_room"}
)
```

#### MongoDBGateway (`mongodb_gateway.py`)

Provides integration with **MongoDB** for document-based data storage.

**Key Features:**
- **Document Storage**: Store element data as MongoDB documents
- **Flexible Schema**: Support for dynamic data structures
- **Aggregation**: Complex data analysis and reporting
- **Scalability**: Handle large volumes of sensor and event data

**Usage Example:**
```python
mongodb_gateway = MongoDBGateway(
    _id="mongo_db",
    connection_string="mongodb://localhost:27017/",
    database="smart_home",
    app=scenario_app
)

# Store sensor readings
await mongodb_gateway.insert_document(
    collection="sensor_data",
    document={
        "element_id": "temperature_sensor_001",
        "reading": 23.5,
        "timestamp": datetime.now(),
        "room": "living_room"
    }
)
```

## Element Lifecycle

### Initialization Phase
1. **Element Creation** - Element instance created with configuration
2. **Component Registration** - Child components added and configured
3. **Application Setup** - Sub-applications initialized and connected
4. **State Initialization** - Element state set to initial values

### Operation Phase
1. **Event Reception** - Receive notifications from components/applications
2. **Event Processing** - Analyze and decide on appropriate responses
3. **State Updates** - Update element state based on events
4. **Script Notification** - Notify parent script of significant changes

### Cleanup Phase
1. **Component Shutdown** - Stop all child components gracefully
2. **Application Termination** - Close sub-applications
3. **Resource Cleanup** - Release resources and connections
4. **State Persistence** - Save final state if needed

## Notification Patterns

### Event-Driven Notifications

Elements respond to various types of events:

```python
class SmartElementExample(BasicElement):
    async def handle_component_notification(self, component_id, event_type, data):
        """Handle notifications from child components"""
        if event_type == "sensor_reading":
            await self.process_sensor_data(component_id, data)
        elif event_type == "actuator_response":
            await self.update_actuator_status(component_id, data)
        elif event_type == "error_occurred":
            await self.handle_component_error(component_id, data)
            
        # Notify script of processed event
        await self.notify_script("component_event_processed", {
            "component": component_id,
            "event": event_type,
            "processed_data": data
        })
```

### State Change Notifications

Elements notify scripts when their state changes:

```python
async def set_active_state(self, active: bool):
    """Change element active state and notify script"""
    old_state = self.active
    self.active = active
    
    if old_state != active:
        await self.notify_script("state_changed", {
            "element_id": self.id,
            "property": "active",
            "old_value": old_state,
            "new_value": active
        })
```

## Script Integration

### Script-Element Communication

Elements integrate with scripts through well-defined interfaces:

```python
# In a script
class HomeAutomationScript(BasicScript):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        # Add elements to script
        self.add_element(
            living_room=RoomElement(room_type="living_space"),
            bedroom=RoomElement(room_type="bedroom"),
            security_system=SecurityElement(mode="armed")
        )
    
    async def handle_element_notification(self, element_id, event_type, data):
        """Handle notifications from elements"""
        if event_type == "motion_detected":
            await self.handle_motion_event(element_id, data)
        elif event_type == "door_opened":
            await self.handle_door_event(element_id, data)
        elif event_type == "alarm_triggered":
            await self.handle_alarm_event(element_id, data)
```

### Element Discovery

Scripts can discover and interact with elements:

```python
# Find elements by type
light_elements = script.get_elements_by_type("smart_light")

# Find elements by room
bedroom_elements = script.get_elements_by_room("bedroom")

# Find elements by capability
dimmable_lights = script.get_elements_by_capability("dimming")
```

## Development Guidelines

### Creating New Elements

When developing new element types:

1. **Inherit from BasicElement** - Use the base class for consistency
2. **Define Clear Purpose** - Each element should represent a specific object type
3. **Implement Notification Handling** - Process events from components/applications
4. **Provide Script Interface** - Expose methods for script interaction
5. **Document Capabilities** - Clearly document what the element can do
6. **Test Thoroughly** - Test all notification paths and state changes

### Best Practices

1. **Single Responsibility** - Each element should represent one logical object
2. **Loose Coupling** - Elements should be independent and reusable
3. **Event-Driven Design** - Use notifications for communication
4. **State Management** - Maintain consistent state across all interactions
5. **Error Handling** - Gracefully handle component failures
6. **Documentation** - Document all notification types and responses

## Example Implementation

Here's a complete example of a custom element:

```python
class SmartThermostatElement(BasicElement):
    """Smart thermostat element with temperature control and scheduling"""
    
    def __init__(self, **kwargs):
        super().__init__(
            sub_type="smart_thermostat",
            **kwargs
        )
        
        # Initialize thermostat-specific state
        self.target_temperature = 22.0
        self.current_temperature = 20.0
        self.mode = "auto"  # auto, heat, cool, off
        self.schedule_active = True
        
    async def _init(self):
        """Initialize thermostat components and applications"""
        await super()._init()
        
        # Add temperature sensor component
        await self.add_component(
            temp_sensor=TemperatureSensor(
                _id=f"{self.id}_temp_sensor",
                app=self.app,
                element=self
            )
        )
        
        # Add HVAC control component
        await self.add_component(
            hvac_controller=HVACController(
                _id=f"{self.id}_hvac",
                app=self.app,
                element=self
            )
        )
        
        # Add scheduling application
        await self.add_application(
            scheduler=ThermostatScheduler(
                _id=f"{self.id}_scheduler",
                app=self.app,
                element=self
            )
        )
        
        # Set up state indicators
        await self.add_state_indicator(
            _id="target_temp",
            title="Target Temperature",
            value=self.target_temperature
        )
        
        await self.add_state_indicator(
            _id="current_temp", 
            title="Current Temperature",
            value=self.current_temperature
        )
        
        await self.add_state_indicator(
            _id="mode",
            title="Operating Mode",
            value=self.mode
        )
    
    async def set_target_temperature(self, temperature: float):
        """Set target temperature and notify script"""
        old_temp = self.target_temperature
        self.target_temperature = temperature
        
        # Update state indicator
        await self.update_state_indicator(
            _id="target_temp",
            value=temperature
        )
        
        # Control HVAC system
        hvac = self.get_component("hvac_controller")
        if hvac:
            await hvac.set_target_temperature(temperature)
        
        # Notify script of temperature change
        await self.notify_script("temperature_changed", {
            "element_id": self.id,
            "old_temperature": old_temp,
            "new_temperature": temperature
        })
    
    async def handle_component_notification(self, component_id, event_type, data):
        """Handle notifications from child components"""
        if event_type == "temperature_reading":
            await self.update_current_temperature(data["temperature"])
        elif event_type == "hvac_status_change":
            await self.handle_hvac_status(data)
        elif event_type == "component_error":
            await self.handle_component_error(component_id, data)
            
        # Always notify script of component events
        await self.notify_script("component_event", {
            "element_id": self.id,
            "component_id": component_id,
            "event_type": event_type,
            "data": data
        })
    
    async def update_current_temperature(self, temperature: float):
        """Update current temperature reading"""
        self.current_temperature = temperature
        
        # Update state indicator
        await self.update_state_indicator(
            _id="current_temp",
            value=temperature
        )
        
        # Check if temperature adjustment is needed
        if abs(self.target_temperature - temperature) > 1.0:
            await self.notify_script("temperature_adjustment_needed", {
                "element_id": self.id,
                "current": temperature,
                "target": self.target_temperature,
                "difference": abs(self.target_temperature - temperature)
            })
```

## See Also

- [Components Documentation](../components/README.md) - Learn about component implementations
- [Scripts Documentation](../scripts/README.md) - Learn about script implementations  
- [Basic Element](basic_element.py) - Base class for all elements
- [Room Element](room_element.py) - Room-specific element implementation
- [Gateway Elements](parse_gateway.py) - Database integration elements 