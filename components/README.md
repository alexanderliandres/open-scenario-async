# Components

## Overview

Components in the scenario_async framework are **simple functional units** that represent basic building blocks like buttons, LEDs, switches, sensors, and other elementary devices or logical entities. They serve as the atomic units of functionality that can be combined to form more complex elements.

## Core Concept

A component represents:
- **Simple devices** - Buttons, LEDs, switches, relays, sensors
- **Basic functionality** - Single-purpose units with specific capabilities
- **Atomic units** - Cannot be broken down into smaller functional parts
- **Reusable building blocks** - Can be combined to create complex systems

## Component Architecture

### Notification System

Components follow a **bidirectional notification architecture**:

1. **Components notify elements** - Report state changes, events, and status updates to their parent element
2. **Components receive from interfaces** - Get commands and updates from interface handlers
3. **Elements orchestrate components** - Coordinate multiple components to achieve complex behavior

```
┌─────────────┐    ┌──────────────┐    ┌───────────────┐
│  Interface  │───▶│  Component   │───▶│    Element    │
│             │    │              │    │               │
└─────────────┘    └──────────────┘    └───────────────┘
   sends commands      processes         receives
   and updates         and notifies      notifications
```

### Composition Pattern

Components are **composed into elements** to create complex functionality:

```
Element (Smart Light)
├── LED Component (brightness control)
├── Button Component (manual control)
├── Motion Sensor Component (automatic trigger)
├── WiFi Component (network connectivity)
└── Power Management Component (energy monitoring)
```

## Component Types

### BasicComponent (`basic_component.py`)

The BasicComponent provides the **foundation** for all component implementations in the framework.

**Key Features:**
- **Interface Management**: Handles connections to various interfaces
- **State Tracking**: Maintains component state and status indicators
- **Notification System**: Sends notifications to parent elements
- **Action Framework**: Provides methods that can be called by interfaces
- **Lifecycle Management**: Handles initialization, operation, and cleanup

**Architecture:**
```
BasicComponent
├── Interface Dictionary
│   ├── Socket Interfaces
│   ├── REST API Interfaces
│   └── Hardware Interfaces
├── State Management
│   ├── Component Status
│   ├── Operation State
│   └── Error Conditions
└── Action System
    ├── Public Methods
    ├── Command Handlers
    └── Event Processors
```

**Usage Example:**
```python
class LEDComponent(BasicComponent):
    def __init__(self, **kwargs):
        super().__init__(
            _id="led_001",
            description="RGB LED with brightness control",
            title="Status LED",
            sub_type="rgb_led",
            **kwargs
        )
        
        # LED-specific state
        self.brightness = 100
        self.color = {"r": 255, "g": 255, "b": 255}
        self.is_on = False
    
    async def _init(self):
        """Initialize LED component"""
        await super()._init()
        
        # Add LED-specific actions
        await self.add_action(
            method=self.turn_on,
            title="turn_on",
            description="Turn LED on"
        )
        
        await self.add_action(
            method=self.turn_off,
            title="turn_off", 
            description="Turn LED off"
        )
        
        await self.add_action(
            method=self.set_brightness,
            title="set_brightness",
            description="Set LED brightness"
        )
    
    async def turn_on(self):
        """Turn LED on and notify element"""
        self.is_on = True
        await self.update_state_indicator(_id="status", value="on")
        
        # Notify parent element
        await self.notify_element("led_state_changed", {
            "component_id": self.id,
            "state": "on",
            "brightness": self.brightness,
            "color": self.color
        })
        
        return {"status": "LED turned on", "brightness": self.brightness}
    
    async def set_brightness(self, brightness: int):
        """Set LED brightness"""
        if 0 <= brightness <= 100:
            self.brightness = brightness
            await self.update_state_indicator(_id="brightness", value=brightness)
            
            # Notify parent element
            await self.notify_element("brightness_changed", {
                "component_id": self.id,
                "brightness": brightness
            })
            
            return {"status": "Brightness set", "brightness": brightness}
        else:
            return {"error": "Brightness must be between 0 and 100"}
```

### Session Component (`session.py`)

The Session component manages **user sessions** and provides session lifecycle management.

**Key Features:**
- **Session Management**: Creates, tracks, and manages user sessions
- **State Persistence**: Maintains session state across interactions
- **Timeout Handling**: Automatically expires inactive sessions
- **Multi-user Support**: Handles multiple concurrent sessions
- **Integration Points**: Connects with authentication and storage systems

**Architecture:**
```
Session Component
├── Session Tracking
│   ├── Active Sessions
│   ├── Session Metadata
│   └── Timeout Management
├── User Management
│   ├── Authentication
│   ├── User Profiles
│   └── Permissions
└── Storage Integration
    ├── Session Data
    ├── User Preferences
    └── Activity Logs
```

**Usage Example:**
```python
session_component = Session(
    _id="user_session_manager",
    description="Manages user sessions for the application",
    app=scenario_app,
    session_timeout=3600  # 1 hour timeout
)

# Create new session
session_id = await session_component.create_session(
    user_id="user_001",
    session_data={"login_time": datetime.now()}
)

# The component notifies the parent element when sessions are created/destroyed
```

**Notification Flow:**
1. **Interface requests session creation** → Component creates session
2. **Component creates session** → Notifies element of new session
3. **Session expires** → Component notifies element of session termination
4. **Element receives notifications** → Updates overall application state

### WebAppSession Component (`web_app_session.py`)

The WebAppSession component provides **web application session management** with HTTP-specific features.

**Key Features:**
- **HTTP Integration**: Handles HTTP-specific session requirements
- **Cookie Management**: Manages session cookies and security
- **CSRF Protection**: Provides cross-site request forgery protection
- **Session Storage**: Integrates with various session storage backends
- **Authentication Integration**: Works with web authentication systems

**Architecture:**
```
WebAppSession Component
├── HTTP Session Management
│   ├── Cookie Handling
│   ├── Session Storage
│   └── Security Features
├── Authentication
│   ├── Login/Logout
│   ├── Token Management
│   └── Permission Checks
└── Integration Points
    ├── Web Interfaces
    ├── Database Storage
    └── Caching Systems
```

**Usage Example:**
```python
web_session = WebAppSession(
    _id="web_session_manager",
    description="Web application session management",
    app=scenario_app,
    cookie_name="session_id",
    secure_cookies=True,
    session_timeout=7200  # 2 hours
)

# Handle web request with session
async def handle_web_request(request):
    session_data = await web_session.get_session_from_request(request)
    if session_data:
        # Process authenticated request
        return await process_authenticated_request(request, session_data)
    else:
        # Redirect to login
        return await redirect_to_login(request)
```

## Component Composition

### Building Elements from Components

Components are combined to create functional elements:

```python
class SmartLightElement(BasicElement):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        # Compose multiple components
        self.led_component = LEDComponent(
            _id=f"{self.id}_led",
            parent_element=self
        )
        
        self.button_component = ButtonComponent(
            _id=f"{self.id}_button",
            parent_element=self
        )
        
        self.sensor_component = MotionSensorComponent(
            _id=f"{self.id}_sensor",
            parent_element=self
        )
        
        # Register components with element
        self.add_component("led", self.led_component)
        self.add_component("button", self.button_component)
        self.add_component("sensor", self.sensor_component)
    
    async def handle_component_notification(self, component_id, event_type, data):
        """Handle notifications from child components"""
        if event_type == "button_pressed":
            # Toggle LED when button is pressed
            if self.led_component.is_on:
                await self.led_component.turn_off()
            else:
                await self.led_component.turn_on()
        
        elif event_type == "motion_detected":
            # Turn on LED when motion is detected
            await self.led_component.turn_on()
            
        elif event_type == "led_state_changed":
            # Update element state based on LED state
            await self.update_element_state(data)
```

### Component Interaction Patterns

Components can interact with each other through their parent element:

```python
class TemperatureControlElement(BasicElement):
    async def handle_component_notification(self, component_id, event_type, data):
        """Coordinate multiple components"""
        if event_type == "temperature_reading":
            temperature = data["temperature"]
            
            # Update display component
            await self.display_component.show_temperature(temperature)
            
            # Control heating/cooling components
            if temperature < self.target_temperature:
                await self.heater_component.turn_on()
                await self.cooler_component.turn_off()
            else:
                await self.heater_component.turn_off()
                await self.cooler_component.turn_on()
            
            # Update status LED
            if abs(temperature - self.target_temperature) < 1.0:
                await self.led_component.set_color("green")
            else:
                await self.led_component.set_color("red")
```

## Interface Integration

### Receiving Commands from Interfaces

Components receive commands and updates from interfaces:

```python
class ButtonComponent(BasicComponent):
    async def handle_interface_command(self, interface_id, command, data):
        """Handle commands from interfaces"""
        if command == "simulate_press":
            # Simulate button press from interface
            await self.simulate_button_press()
            
        elif command == "set_sensitivity":
            # Update button sensitivity from interface
            self.sensitivity = data.get("sensitivity", 50)
            await self.update_state_indicator(_id="sensitivity", value=self.sensitivity)
        
        elif command == "get_status":
            # Return current button status to interface
            return {
                "pressed": self.is_pressed,
                "sensitivity": self.sensitivity,
                "press_count": self.press_count
            }
    
    async def simulate_button_press(self):
        """Simulate button press and notify element"""
        self.is_pressed = True
        self.press_count += 1
        
        # Notify parent element
        await self.notify_element("button_pressed", {
            "component_id": self.id,
            "press_count": self.press_count,
            "timestamp": datetime.now()
        })
        
        # Reset button state after brief delay
        await asyncio.sleep(0.1)
        self.is_pressed = False
```

### Sending Updates to Interfaces

Components can send updates to connected interfaces:

```python
class SensorComponent(BasicComponent):
    async def start_monitoring(self):
        """Start sensor monitoring and report to interfaces"""
        while self.is_monitoring:
            # Read sensor value
            sensor_value = await self.read_sensor()
            
            # Update internal state
            await self.update_state_indicator(_id="sensor_value", value=sensor_value)
            
            # Notify parent element
            await self.notify_element("sensor_reading", {
                "component_id": self.id,
                "value": sensor_value,
                "timestamp": datetime.now()
            })
            
            # Send update to connected interfaces
            await self.send_to_interfaces("sensor_update", {
                "sensor_id": self.id,
                "value": sensor_value,
                "status": "normal" if sensor_value < 100 else "alarm"
            })
            
            await asyncio.sleep(self.monitoring_interval)
```

## Component Lifecycle

### Initialization Phase
1. **Component Creation** - Component instance created with configuration
2. **Interface Registration** - Component registers with required interfaces
3. **State Setup** - Initialize component state and state indicators
4. **Action Registration** - Register callable actions and methods

### Operation Phase
1. **Command Processing** - Handle commands from interfaces
2. **State Monitoring** - Monitor component state and conditions
3. **Event Generation** - Generate events for parent element
4. **Interface Communication** - Send updates to connected interfaces

### Cleanup Phase
1. **Interface Disconnection** - Disconnect from all interfaces
2. **State Persistence** - Save component state if needed
3. **Resource Cleanup** - Release hardware resources and connections
4. **Notification** - Notify parent element of shutdown

## Development Guidelines

### Creating New Components

When developing new component types:

1. **Inherit from BasicComponent** - Use the base class for consistency
2. **Define Single Purpose** - Each component should have one clear function
3. **Implement Interface Handlers** - Handle commands from interfaces appropriately
4. **Provide Element Notifications** - Notify parent elements of significant events
5. **Maintain State Consistency** - Keep component state accurate and up-to-date
6. **Document Interface Contract** - Clearly document expected commands and notifications

### Best Practices

1. **Keep It Simple** - Components should be simple and focused
2. **Stateless When Possible** - Minimize internal state complexity
3. **Clear Interfaces** - Provide clear methods for interaction
4. **Error Handling** - Handle errors gracefully and notify appropriately
5. **Testing** - Test all interface commands and state transitions
6. **Documentation** - Document component capabilities and usage

## Example Implementation

Here's a complete example of a custom component:

```python
class RelayComponent(BasicComponent):
    """Relay component for controlling electrical switches"""
    
    def __init__(self, **kwargs):
        super().__init__(
            sub_type="relay_switch",
            **kwargs
        )
        
        # Relay-specific state
        self.is_closed = False
        self.switch_count = 0
        self.max_switches = 10000  # Relay lifetime
        
    async def _init(self):
        """Initialize relay component"""
        await super()._init()
        
        # Add relay-specific actions
        await self.add_action(
            method=self.close_relay,
            title="close_relay",
            description="Close relay switch"
        )
        
        await self.add_action(
            method=self.open_relay,
            title="open_relay",
            description="Open relay switch"
        )
        
        await self.add_action(
            method=self.toggle_relay,
            title="toggle_relay",
            description="Toggle relay state"
        )
        
        # Set up state indicators
        await self.add_state_indicator(
            _id="relay_state",
            title="Relay State",
            value="open"
        )
        
        await self.add_state_indicator(
            _id="switch_count",
            title="Switch Count",
            value=0
        )
    
    async def close_relay(self):
        """Close relay and notify element"""
        if not self.is_closed:
            self.is_closed = True
            self.switch_count += 1
            
            # Update state indicators
            await self.update_state_indicator(_id="relay_state", value="closed")
            await self.update_state_indicator(_id="switch_count", value=self.switch_count)
            
            # Notify parent element
            await self.notify_element("relay_state_changed", {
                "component_id": self.id,
                "state": "closed",
                "switch_count": self.switch_count
            })
            
            # Check relay lifetime
            if self.switch_count >= self.max_switches:
                await self.notify_element("relay_lifetime_exceeded", {
                    "component_id": self.id,
                    "switch_count": self.switch_count,
                    "max_switches": self.max_switches
                })
            
            return {"status": "Relay closed", "switch_count": self.switch_count}
        else:
            return {"status": "Relay already closed"}
    
    async def open_relay(self):
        """Open relay and notify element"""
        if self.is_closed:
            self.is_closed = False
            self.switch_count += 1
            
            # Update state indicators
            await self.update_state_indicator(_id="relay_state", value="open")
            await self.update_state_indicator(_id="switch_count", value=self.switch_count)
            
            # Notify parent element
            await self.notify_element("relay_state_changed", {
                "component_id": self.id,
                "state": "open",
                "switch_count": self.switch_count
            })
            
            return {"status": "Relay opened", "switch_count": self.switch_count}
        else:
            return {"status": "Relay already open"}
    
    async def toggle_relay(self):
        """Toggle relay state"""
        if self.is_closed:
            return await self.open_relay()
        else:
            return await self.close_relay()
    
    async def handle_interface_command(self, interface_id, command, data):
        """Handle commands from interfaces"""
        if command == "close":
            return await self.close_relay()
        elif command == "open":
            return await self.open_relay()
        elif command == "toggle":
            return await self.toggle_relay()
        elif command == "get_status":
            return {
                "state": "closed" if self.is_closed else "open",
                "switch_count": self.switch_count,
                "remaining_switches": self.max_switches - self.switch_count
            }
        else:
            return {"error": f"Unknown command: {command}"}
```

## Session Management

### Session Watchdog

The framework includes a **Session Watchdog** system (documented in `SESSION_WATCHDOG.md`) that monitors session components for:

- **Session Timeout Detection** - Identifies expired sessions
- **Resource Cleanup** - Cleans up abandoned session resources
- **Health Monitoring** - Monitors session component health
- **Automatic Recovery** - Attempts to recover from session failures

### Session Integration

Session components integrate with the watchdog system:

```python
class CustomSessionComponent(BasicComponent):
    async def _init(self):
        await super()._init()
        
        # Register with session watchdog
        if self.app and hasattr(self.app, 'session_watchdog'):
            await self.app.session_watchdog.register_session_component(self)
    
    async def handle_watchdog_check(self):
        """Handle health checks from session watchdog"""
        return {
            "status": "healthy",
            "active_sessions": len(self.active_sessions),
            "expired_sessions": len(self.expired_sessions),
            "memory_usage": self.get_memory_usage()
        }
```

## See Also

- [Elements Documentation](../elements/README.md) - Learn about element implementations
- [Interfaces Documentation](../interfaces/README.md) - Learn about interface implementations
- [Basic Component](basic_component.py) - Base class for all components
- [Session Component](session.py) - Session management implementation
- [Web App Session](web_app_session.py) - Web application session handling
- [Session Watchdog](SESSION_WATCHDOG.md) - Session monitoring and management 