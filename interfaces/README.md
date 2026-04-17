# Scenario Async Interfaces

This directory contains interface implementations for the Scenario Async framework. Interfaces handle specific communication protocols and message formats, providing a standardized way to interact with external systems and clients.

## Overview

Interfaces in the Scenario Async framework follow a hierarchical structure:

```
BasicInterface (base class)
├── RestApiInterface (HTTP/REST communication)
├── PCBInterface (PCB device communication)
└── SocketInterface (socket-based communication)
    ├── JSONSocketInterface (JSON message handling)
    └── TextSocketInterface (text message handling)
```

## BasicInterface

The `BasicInterface` class is the foundation for all interfaces in the framework. It provides:

### Core Features
- **Standardized Lifecycle**: Common `start()`, `stop()`, and `destroy()` methods
- **Framework Integration**: Seamless integration with ScenarioApp and middleware
- **Error Handling**: Consistent error reporting and status codes
- **Logging Support**: Built-in logging capabilities
- **Async Support**: Full asynchronous operation support

### Key Methods
- `async def start() -> int`: Initialize and start the interface
- `async def stop() -> int`: Stop the interface gracefully
- `async def destroy()`: Clean up resources and prepare for removal
- `async def get_status() -> Dict[str, Any]`: Get current interface status
- `async def handle_message(message) -> int`: Process incoming messages

### Usage Pattern
```python
class CustomInterface(BasicInterface):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Custom initialization
    
    async def start(self) -> int:
        # Custom start logic
        return await super().start()
    
    async def handle_message(self, message) -> int:
        # Custom message handling
        return StatusCode.SUCCESS
```

## SocketInterface

The `SocketInterface` class extends `BasicInterface` to handle socket-based communication. It serves as a message handler for socket connections managed by `SocketServer` middleware.

### Architecture Principle
**Important**: SocketInterface implementations are **message handlers only**. They do not:
- Bind to sockets
- Listen for connections
- Manage client connections
- Handle socket operations

Instead, they:
- Parse and validate message formats
- Process message content
- Provide application-specific logic
- Return processing results

### Key Features
- **Message Format Support**: Handles specific message formats (JSON, text, etc.)
- **Format Validation**: Uses `can_handle()` to determine message compatibility
- **Delegation Architecture**: Registered with SocketServer for message routing
- **Protocol Independence**: Focuses on message content, not transport details

### Core Methods
- `can_handle(message: str) -> bool`: Check if this interface can process the message
- `async def handle(client_id: str, message: str) -> Tuple[int, Any]`: Process a complete message and return (status_code, result)
- `async def get_status() -> Dict[str, Any]`: Get interface status and statistics

### Return Format
The `handle()` method now returns a tuple containing:
- **Status Code** (int): `StatusCode.SUCCESS` or `StatusCode.FAILURE`
- **Result** (Any): The actual result of the operation, or `None` if no result

This allows clients to receive both the operation status and the actual data returned by the function call.

**Example**:
```python
# Interface processes message and returns result
status_code, result = await interface.handle(client_id, message)

if status_code == StatusCode.SUCCESS:
    # result contains the actual function return value
    print(f"Operation succeeded: {result}")
else:
    # result is None for failures
    print("Operation failed")
```

### Integration with SocketServer
SocketServer manages the socket daemon and delegates messages to appropriate SocketInterface handlers:

```python
# SocketServer creates and registers interfaces
socket_server = SocketServer(host="0.0.0.0", port=5555)
interface_id = await socket_server.create_socket_interface(
    interface_name="json_handler",
    message_format="json"
)

# SocketServer handles client connections and message routing
# Interfaces only process the message content
```

## JSONSocketInterface

Specialized SocketInterface for handling JSON-formatted messages, typically from scenario objects making remote procedure calls.

### Message Format
Expects JSON messages with this structure:
```json
{
    "id": "object_identifier",
    "type": "object_type", 
    "function_name": "method_to_call",
    "args": [],
    "kwargs": {}
}
```

### Features
- **JSON Validation**: Uses `is_json()` to validate message format
- **Scenario Integration**: Automatically routes calls to scenario objects
- **Function Execution**: Supports both sync and async method calls
- **Error Handling**: Comprehensive error reporting for invalid requests
- **Size Limits**: Maximum 10MB message size for safety

### Message Processing Flow
1. **Validation**: Check if message starts with "{" and is valid JSON
2. **Parsing**: Extract object ID, function name, and parameters
3. **Object Lookup**: Find the target scenario object in the application
4. **Execution**: Call the specified function with provided arguments
5. **Response**: Return (status_code, actual_result) tuple

### Client-Server Communication
```python
# Client sends JSON message:
{
    "id": "sensor_001", 
    "type": "sensor",
    "function_name": "get_reading",
    "args": [],
    "kwargs": {"unit": "celsius"}
}

# JSONSocketInterface processes the message:
# 1. Validates JSON format
# 2. Finds sensor_001 object
# 3. Calls sensor_001.get_reading(unit="celsius")
# 4. Returns (StatusCode.SUCCESS, actual_reading_value)

# SocketServer sends actual result back to client:
# If sensor reading returns {"temperature": 23.5, "unit": "celsius"}
# Client receives: {"temperature": 23.5, "unit": "celsius"}
```

### Error Conditions
- Invalid JSON format
- Missing required fields (id, function_name)
- Object not found in application
- Function not found on object
- Exception during function execution

### Important Considerations

#### Enhanced Stream-Based Processing
**New Enhancement**: The `can_handle()` method now properly supports stream processing by detecting both complete and partial JSON data structures.

**How it works**: The enhanced `can_handle()` method uses two functions:
- `is_json()`: Detects complete, valid JSON messages
- `is_partial_json()`: Detects incomplete but valid JSON structures (partial messages)

**Examples**:
```python
# Complete JSON - can_handle() returns True
'{"id": "sensor_001", "type": "sensor", "function_name": "get_reading"}'

# Partial JSON - can_handle() returns True (keep reading)
'{"id": "sensor_001", "type": "sen'

# Not JSON - can_handle() returns False (pass to text handlers)
'DEVICE_HEARTBEAT'
```

**Stream Processing Flow**:
```python
# Correct approach for socket streams:
class SocketServer:
    async def handle_client(self, reader, writer):
        # Read initial data
        data = await reader.read(4096)
        message = data.decode()
        
        # Check if any JSON interface can handle it
        for interface in json_interfaces:
            if interface.can_handle(message):
                # If partial JSON, keep reading until complete
                while is_partial_json(message) and not is_json(message):
                    more_data = await reader.read(1024)
                    if not more_data:
                        break
                    message += more_data.decode()
                
                # Process complete message
                if is_json(message):
                    result = await interface.handle(client_id, message)
                    if result == StatusCode.SUCCESS:
                        break
```

**Why this approach is better**:
1. **Single responsibility**: `can_handle()` only validates format, doesn't read data
2. **No nested loops**: Stream reading happens in the main server loop
3. **Clear separation**: Format detection vs. data reading vs. message processing
4. **Better error handling**: Each step can be handled independently
5. **Eliminates race conditions**: Only one place reads from the stream

**Deprecated Methods**:
- `handle_from_stream()` is no longer needed and should not be used
- Stream reading is now handled by the SocketServer's main loop
- Interfaces focus purely on message validation and processing

## TextSocketInterface

Specialized SocketInterface for handling plain text messages, typically from devices or simple client applications.

### Message Format
Accepts any plain text that is **not** valid JSON. This includes:
- Device commands: `"LED_ON"`, `"TEMP_READ"`, `"STATUS"`
- Simple protocols: `"GET /status"`, `"SET brightness 75"`
- Custom formats: `"DEVICE:123:COMMAND:RESET"`

### Features
- **Text Validation**: Uses inverse JSON validation (not JSON = text)
- **Protocol Flexibility**: Can handle any custom text-based protocol
- **Device Integration**: Designed for simple device communication
- **Extensible Processing**: Easy to extend for specific device protocols
- **Logging**: Comprehensive message logging for debugging

### Message Processing Flow
1. **Validation**: Ensure message is not valid JSON
2. **Logging**: Record the received message
3. **Processing**: Apply custom business logic (extensible)
4. **Response**: Return processing status

### Usage Example
```python
# Client sends text message: "LED_ON"

# TextSocketInterface processes:
# 1. Validates it's not JSON (✓)
# 2. Logs: "Received device message from client: LED_ON"
# 3. Applies custom logic (can be extended)
# 4. Returns StatusCode.SUCCESS

# Extending for custom protocols:
class DeviceTextInterface(TextSocketInterface):
    async def handle(self, client_id: str, message: str) -> int:
        if message.startswith("LED_"):
            return await self.handle_led_command(message)
        elif message.startswith("TEMP_"):
            return await self.handle_temp_command(message)
        else:
            return await super().handle(client_id, message)
```

### Extensibility
The TextSocketInterface is designed to be extended for specific protocols:

```python
class CustomProtocolInterface(TextSocketInterface):
    async def handle(self, client_id: str, message: str) -> int:
        # Parse custom protocol
        parts = message.split(":")
        if len(parts) >= 2:
            device_id = parts[0]
            command = parts[1]
            
            # Route to specific device handler
            return await self.route_to_device(device_id, command)
        
        # Fallback to parent
        return await super().handle(client_id, message)
```

## Interface Registration and Management

### Creating Interfaces
Interfaces are typically created and managed by middleware:

```python
# Through SocketServer
json_interface_id = await socket_server.create_socket_interface(
    interface_name="scenario_handler",
    message_format="json"
)

text_interface_id = await socket_server.create_socket_interface(
    interface_name="device_handler", 
    message_format="text"
)
```

### Interface Lifecycle
1. **Creation**: Interface instance created with appropriate configuration
2. **Initialization**: `run_init()` called to set up the interface
3. **Registration**: Interface registered with middleware for message delegation
4. **Operation**: Interface processes messages via `handle()` method
5. **Removal**: Interface unregistered and `destroy()` called for cleanup

### Best Practices
- **Single Responsibility**: Each interface should handle one message format
- **Stateless Processing**: Avoid storing client-specific state in interfaces
- **Error Handling**: Always return appropriate StatusCode values
- **Logging**: Use the framework logger for consistent output
- **Performance**: Keep message processing efficient and non-blocking

## Framework Integration

### With SocketServer
```python
# SocketServer manages socket operations
server = SocketServer(host="0.0.0.0", port=5555)

# Interfaces handle message processing
await server.create_socket_interface("json_api", "json")
await server.create_socket_interface("device_comm", "text")

# Server routes messages to appropriate interfaces
await server.start()
```

### With Applications
```python
# Interfaces have access to the main application
interface = JSONSocketInterface(app=my_app)

# Can access scenario objects through the app
sc_obj = await interface.app.get_object(_id="sensor_001")
```

### Status and Monitoring
```python
# Get interface status
status = await interface.get_status()
print(f"Interface: {status['interface_id']}")
print(f"Format: {status['message_format']}")

# List all interfaces in a server
interfaces = await socket_server.list_socket_interfaces()
for interface_id, status in interfaces.items():
    print(f"{interface_id}: {status['message_format']}")
```

## Files in This Directory

- **`basic_interface.py`**: Base interface class with core functionality
- **`socket_interface.py`**: Socket-based interface implementations
- **`rest_api_interface.py`**: HTTP REST API interface
- **`pcb_interface.py`**: PCB device communication interface
- **`socket_interface_multisocket.py`**: Alternative multi-socket implementation
- **`__init__.py`**: Module initialization and exports

## Development Guidelines

When creating new interfaces:

1. **Inherit from BasicInterface**: Always extend the base class
2. **Follow Naming Conventions**: Use descriptive names ending in "Interface"
3. **Implement Required Methods**: Ensure `can_handle()` and `handle()` are implemented
4. **Use Framework Utilities**: Leverage StatusCode, logger, and other framework tools
5. **Document Protocol**: Clearly document the expected message format
6. **Test Thoroughly**: Test with various message formats and error conditions
7. **Handle Errors Gracefully**: Never let exceptions propagate unhandled

## See Also

- **Middleware Documentation**: How interfaces integrate with middleware
- **Application Documentation**: How to access scenario objects
- **Status Codes**: Available return codes for interface methods
- **Logging**: Framework logging conventions and utilities 