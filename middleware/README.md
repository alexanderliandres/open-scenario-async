# Middleware

## Overview

Middleware in the scenario_async framework provides an abstraction layer for services that are reachable via network protocols, communication buses, or other transport mechanisms. Middleware components act as intermediaries between external clients and the internal application logic, handling the low-level communication details and message routing.

## Core Concept

A middleware component:
- **Abstracts communication protocols** - Handles the specifics of network protocols (TCP, HTTP, WebSocket, etc.)
- **Manages connections** - Establishes, maintains, and closes connections with clients
- **Routes messages** - Directs incoming messages to appropriate interface handlers
- **Provides service endpoints** - Exposes the application functionality through well-defined entry points

## Middleware Components

### SocketServer (`socket_server.py`)

The SocketServer abstracts a **Socket Daemon** that provides TCP-based communication capabilities.

**Key Features:**
- **Message Reception**: Listens for incoming TCP connections and receives messages
- **Interface Routing**: Automatically determines which of its registered interfaces can handle each incoming message
- **Protocol Support**: Supports multiple message formats (JSON, plain text, binary)
- **Connection Management**: Handles multiple concurrent client connections
- **Thread Safety**: Uses async/await patterns for concurrent message processing

**Architecture:**
```
Client 1 ──┐
           ├── SocketServer ──┐
Client 2 ──┘                 ├── Interface A (JSON handler)
                              ├── Interface B (Text handler)
                              └── Interface C (Binary handler)
```

**Usage Example:**
```python
# Create socket server
socket_server = SocketServer(
    host="0.0.0.0",
    port=5555,
    app=app
)

# Register interfaces
await socket_server.create_socket_interface(
    interface_name="json_api",
    message_format="json"
)
```

### RestApiServer (`rest_api_server.py`)

The RestApiServer abstracts an **HTTP Daemon** that provides RESTful API capabilities.

**Key Features:**
- **HTTP Request Handling**: Processes incoming HTTP requests (GET, POST, PUT, DELETE, etc.)
- **Endpoint Registration**: Dynamically registers REST API endpoints from interface definitions
- **FastAPI Integration**: Built on FastAPI for high performance and automatic documentation
- **Parameter Injection**: Automatically handles path parameters, query parameters, and request bodies
- **Response Formatting**: Converts Python objects to appropriate HTTP responses

**Architecture:**
```
HTTP Client ──┐
              ├── RestApiServer ──┐
Browser ──────┘                  ├── GET /health (HealthCheckInterface)
                                 ├── GET /{id}/methods (GetMethodsInterface)
                                 └── POST /{id}/execute/{method} (ExecuteMethodInterface)
```

**Usage Example:**
```python
# Create REST API server
rest_server = RestApiServer(
    host="127.0.0.1", 
    port=8000,
    app=app
)

# Interfaces register themselves automatically using decorators
class HealthCheckInterface(RestApiInterface):
    @RestApiInterface.endpoint(method="GET", path="/health")
    async def health_check(self):
        return {"status": "ok"}
```

### ParseGateway (`parse_gateway.py`)

The ParseGateway abstracts a **Parse Server Service** that provides backend-as-a-service communication capabilities.

**Key Features:**
- **HTTP & WebSocket Communication**: Establishes connections with Parse Server for both REST API and real-time operations
- **Schema Management**: Automatically creates and caches Parse class schemas
- **LiveQuery Support**: Provides real-time data subscriptions through WebSocket connections
- **Interface Registration**: Allows Parse interfaces to register for specific class management
- **State Monitoring**: Tracks connection status, active subscriptions, and cached schemas
- **Async Operations**: Uses aiohttp for async HTTP operations and websockets for real-time communication

**Architecture:**
```
Parse Interfaces ──┐
                   ├── ParseGateway ──┬── Parse Server (HTTP)
Application Logic ─┘                 └── Parse Server (WebSocket)
```

**Usage Example:**
```python
# Create Parse gateway
parse_gateway = ParseGateway(
    app=app,
    http_url="http://localhost:1337/parse",
    ws_url="ws://localhost:1337",
    app_id="YOUR_APP_ID",
    js_key="YOUR_JS_KEY",
    master_key="YOUR_MASTER_KEY"
)

# Connect to Parse Server
await parse_gateway.connect()

# Register interfaces for specific classes
await parse_gateway.register_interface(
    interface_id="user_class",
    interface=user_interface
)

# Subscribe to real-time updates
await parse_gateway.subscribe(
    class_name="User",
    query={"active": True},
    handlers={
        "create": handle_user_created,
        "update": handle_user_updated,
        "delete": handle_user_deleted
    }
)
```

### MongoDBGateway (`mongodb_gateway.py`)

The MongoDBGateway abstracts a **MongoDB Service** that provides database communication capabilities.

**Key Features:**
- **Database Connection Management**: Establishes, maintains, and closes connections with MongoDB
- **Collection Operations**: Provides comprehensive CRUD operations for MongoDB collections
- **Interface Registration**: Allows MongoDB interfaces to register for specific collections
- **State Monitoring**: Tracks connection status, database information, and collection counts
- **Async Operations**: Uses Motor for async MongoDB operations

**Architecture:**
```
MongoDB Interfaces ──┐
                     ├── MongoDBGateway ──── MongoDB Server
Application Logic ───┘
```

**Usage Example:**
```python
# Create MongoDB gateway
mongo_gateway = MongoDBGateway(
    app=app,
    connection_string="mongodb://localhost:27017",
    database_name="my_database"
)

# Connect to MongoDB
await mongo_gateway.connect()

# Register interfaces for specific collections
await mongo_gateway.create_interface(
    interface_id="users_collection",
    interface=users_interface
)
```

### BasicMiddleware (`basic_middleware.py`)

The BasicMiddleware provides a **base class** for all middleware implementations.

**Key Features:**
- **Common Interface**: Standardized methods for starting, stopping, and managing middleware
- **Lifecycle Management**: Handles initialization, startup, and shutdown procedures
- **Error Handling**: Provides consistent error handling and logging
- **Integration Points**: Defines how middleware components integrate with the main application

## Message Flow

The typical message flow through middleware components:

1. **External Request** - Client sends a request (TCP message, HTTP request, etc.)
2. **Middleware Reception** - Middleware component receives and parses the request
3. **Interface Routing** - Middleware determines which interface should handle the request
4. **Interface Processing** - Selected interface processes the request according to its logic
5. **Response Generation** - Interface generates a response
6. **Middleware Response** - Middleware formats and sends the response back to the client

```
┌─────────────┐    ┌──────────────┐    ┌───────────────┐    ┌─────────────────┐
│   Client    │───▶│  Middleware  │───▶│   Interface   │───▶│   Application   │
│             │◀───│              │◀───│               │◀───│      Logic      │
└─────────────┘    └──────────────┘    └───────────────┘    └─────────────────┘
```

## Configuration

Middleware components are typically configured through the application settings:

```python
settings = {
    # Socket Server Configuration
    "socket_server_ip": "0.0.0.0",
    "socket_server_port": 5555,
    "socket_server_dns": "8.8.8.8",
    
    # REST API Server Configuration  
    "rest_api_server_host": "127.0.0.1",
    "rest_api_server_port": 8000,
}

app = ScenarioApp(settings=settings)
```

## Development Guidelines

When creating new middleware components:

1. **Inherit from BasicMiddleware** - Use the base class for consistency
2. **Implement Async Methods** - Use async/await for all I/O operations
3. **Handle Errors Gracefully** - Provide comprehensive error handling and logging
4. **Support Interface Registration** - Allow interfaces to register themselves dynamically
5. **Document Protocols** - Clearly document supported message formats and protocols
6. **Test Thoroughly** - Include tests for connection handling, message routing, and error conditions

## See Also

- [Interfaces Documentation](../interfaces/README.md) - Learn about interface implementations
- [Basic Middleware](basic_middleware.py) - Base class for all middleware
- [Socket Server Implementation](socket_server.py) - TCP socket communication
- [REST API Server Implementation](rest_api_server.py) - HTTP REST API communication 