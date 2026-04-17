# Session and WebAppSession Classes Documentation

## Overview

This document describes the Session and WebAppSession classes, which provide session management functionality with ScenarioWatchdog integration for automatic session lifecycle management.

## Architecture

### Inheritance Hierarchy

```
ScenarioBasic (scenario_async/utils/scenario_basic.py)
    ↓
BasicComponent (scenario_async/components/basic_component.py)
    ↓
Session (v2/backend/components/session.py)
    ↓
WebAppSession (v2/backend/components/web_app_session.py)
```

### Key Benefits of This Architecture

1. **Code Reuse**: Both classes inherit common functionality from `ScenarioBasic` and `BasicComponent`
2. **Method Inheritance**: Standard methods like `to_json()`, `__str__()`, `get_data()`, `update()`, etc. are inherited
3. **Separation of Concerns**: Base `Session` handles core session management, `WebAppSession` adds web-specific features
4. **Framework Integration**: Seamless integration with the scenario framework through `BasicComponent`

## Session Class

### Purpose
The base `Session` class provides core session management functionality including authentication, data storage, preferences, action logging, and ScenarioWatchdog integration.

### Key Features
- **Authentication Management**: User login/logout, session validation
- **Data Storage**: Session data, preferences, action logging
- **Lifecycle Management**: Session creation, expiry, termination
- **Security**: CSRF tokens, IP tracking, user agent validation
- **ScenarioWatchdog Integration**: Automatic session management with configurable limits

### Inherited Methods (from ScenarioBasic/BasicComponent)
- `to_json()` - JSON serialization
- `__str__()`, `__repr__()` - String representations
- `get_data()` - Get object data
- `update()` - Update object state
- `subscribe()`, `unsubscribe()` - Notification system
- `add_action()`, `remove_action()` - Action management
- `add_state_indicator()`, `update_state_indicator()` - State tracking

### Session-Specific Methods
- `authenticate(user_id)` - Authenticate user
- `logout()` - Log out user
- `is_valid()` - Check session validity
- `touch()` - Update last accessed time
- `refresh_session()` - Extend session lifetime
- `terminate_session()` - Terminate session
- `set_session_data()`, `get_session_data()` - Session data management
- `log_action()` - Log user actions
- `set_preference()`, `get_preference()` - User preferences
- `calculate_session_metrics()` - Calculate session metrics

### ScenarioWatchdog Integration Methods
- `subscribe_to_watchdog()` - Subscribe to watchdog monitoring
- `unsubscribe_from_watchdog()` - Unsubscribe from watchdog
- `get_watchdog_subscription_status()` - Get subscription status
- `_perform_session_check()` - Internal session validation
- `_handle_session_cleanup()` - Handle cleanup based on rules
- `_count_active_sessions()` - Count active sessions
- `_save_session_to_database()` - Save session to DB
- `_remove_session_from_memory()` - Remove from memory
- `_delete_session()` - Delete invalid session

## WebAppSession Class

### Purpose
The `WebAppSession` class extends `Session` with web application-specific functionality including navigation tracking, device detection, performance monitoring, error tracking, and marketing analytics.

### Key Features (Additional to Session)
- **Navigation Tracking**: Page views, navigation history, entry/exit points
- **Device Detection**: Browser, OS, device type, screen resolution
- **Performance Monitoring**: DNS, connection, response times
- **Error Tracking**: JavaScript, network, performance errors
- **Marketing Analytics**: UTM parameters, campaign tracking
- **User Interaction**: Clicks, form submissions, scroll depth, downloads
- **Geographic Information**: Country, region, city, coordinates

### Web-Specific Methods
- `set_web_context()` - Set web context (domain, protocol, etc.)
- `navigate_to()` - Record page navigation
- `log_page_view()` - Log page view events
- `set_device_info()` - Set browser/device information
- `set_location_info()` - Set geographic location
- `set_utm_parameters()` - Set marketing campaign parameters
- `record_performance_timing()` - Record performance metrics
- `record_user_interaction()` - Record user interactions
- `record_error()` - Record error events
- `calculate_web_session_metrics()` - Calculate comprehensive web metrics

### Inherited Functionality
All methods from `Session` class are available, plus all inherited methods from `BasicComponent` and `ScenarioBasic`.

## ScenarioWatchdog Integration

### Session Management Rules

The watchdog integration implements the following rules:

1. **Invalid Session Deletion**: Sessions that fail validation are immediately deleted
2. **Session Limit Management**: When active sessions exceed `MAX_SESSIONS` (default: 100), valid sessions are saved to database and removed from memory
3. **Automatic Monitoring**: Subscribed sessions are automatically checked at regular intervals

### Configuration

```python
# Set maximum sessions (class attribute)
Session.MAX_SESSIONS = 100  # Default value

# Subscribe to watchdog
session.subscribe_to_watchdog()

# Check subscription status
status = session.get_watchdog_subscription_status()
```

### Watchdog Workflow

1. **Subscription**: Session subscribes to watchdog with `condition_value="session_check"`
2. **Monitoring**: Watchdog periodically sends notifications to subscribed sessions
3. **Validation**: Session performs validity check (`_perform_session_check()`)
4. **Cleanup**: Based on validity and session count, appropriate cleanup action is taken:
   - Invalid sessions → Deleted immediately
   - Valid sessions over limit → Saved to database, removed from memory
   - Valid sessions within limit → No action

## Usage Examples

### Basic Session Usage

```python
from v2.backend.components.session import Session

# Create session
session = Session(
    app=app,
    user_id="user123",
    timeout_minutes=60
)

# Authenticate user
session.authenticate("user123")

# Store session data
session.set_session_data("cart_items", ["item1", "item2"])

# Subscribe to watchdog
session.subscribe_to_watchdog()

# Use inherited methods
session_json = session.to_json()  # From ScenarioBasic
session_data = session.get_data()  # From ScenarioBasic
```

### WebAppSession Usage

```python
from v2.backend.components.web_app_session import WebAppSession

# Create web session
web_session = WebAppSession(
    app=app,
    user_id="user123",
    timeout_minutes=60
)

# Set web context
web_session.set_web_context(
    domain="example.com",
    protocol="https",
    secure=True
)

# Track navigation
web_session.navigate_to("/home", "Home Page", load_time=1.2)
web_session.navigate_to("/products", "Products", load_time=0.8)

# Record user interactions
web_session.record_user_interaction("click", {"element": "buy_button"})
web_session.record_user_interaction("form_submit", {"form": "checkout"})

# Set device info
web_session.set_device_info(
    browser_name="Chrome",
    browser_version="91.0",
    device_type="desktop"
)

# Calculate metrics (includes base session metrics + web metrics)
metrics = web_session.calculate_web_session_metrics()

# All Session methods are available
web_session.subscribe_to_watchdog()
web_session.set_session_data("preferences", {"theme": "dark"})

# Use inherited methods
web_json = web_session.to_json()  # From ScenarioBasic
web_data = web_session.get_data()  # From ScenarioBasic
```

## Method Inheritance Summary

### From ScenarioBasic
- `to_json()`, `__str__()`, `__repr__()` - Serialization and representation
- `get_data()`, `get_basic_data()`, `get_parse_data()` - Data access
- `subscribe()`, `unsubscribe()`, `notify()` - Notification system
- `add_action()`, `remove_action()`, `get_actions()` - Action management
- `add_state_indicator()`, `update_state_indicator()` - State tracking
- `create_task()`, `destroy()` - Lifecycle management

### From BasicComponent
- `activate()`, `deactivate()`, `restore()` - Component lifecycle
- `update()` - State updates with component-specific indicators
- `get_parse_data()` - Parse database integration

### Session-Specific
- Authentication, session data, preferences, security
- Session validation, lifecycle management
- ScenarioWatchdog integration

### WebAppSession-Specific
- Web navigation, device detection, performance monitoring
- Error tracking, marketing analytics, user interactions
- Geographic information, UTM parameters

## Benefits of Refactoring

1. **Reduced Code Duplication**: Removed duplicate implementations of `to_dict()`, `__str__()`, etc.
2. **Better Inheritance**: Proper use of parent class methods and functionality
3. **Maintainability**: Changes to base classes automatically benefit derived classes
4. **Consistency**: All classes follow the same patterns and conventions
5. **Framework Integration**: Seamless integration with the scenario framework
6. **Performance**: Reduced memory footprint and faster execution

## Migration Guide

### For Existing Code

The refactoring maintains backward compatibility. Existing code should continue to work without changes:

```python
# These methods still work the same way
session = Session(user_id="user123")
session.authenticate("user123")
session.set_session_data("key", "value")
session_info = session.get_session_info()  # Uses inherited get_data()

# WebAppSession retains all functionality
web_session = WebAppSession(user_id="user123")
web_session.navigate_to("/page")
web_session.set_device_info(browser_name="Chrome")
```

### New Recommended Patterns

```python
# Use inherited methods when possible
session_json = session.to_json()  # Instead of custom serialization
session_data = session.get_data()  # Instead of to_dict()

# Leverage state indicators for monitoring
session.add_state_indicator("custom_metric", "Custom Metric", 42)
session.update_state_indicator("custom_metric", 43)

# Use framework actions
session.add_action(method=custom_method, title="Custom Action")
```

This refactoring provides a cleaner, more maintainable codebase while preserving all existing functionality and adding the benefits of proper inheritance from the scenario framework.

```bash
cd backend/examples
python3 session_watchdog_demo.py
```

## Integration Notes

- Sessions automatically unsubscribe from watchdog when terminated
- Watchdog subscription status is included in session dictionary representations
- Parse data includes watchdog-related fields for database storage
- All session management operations are logged for debugging

## Troubleshooting

### Common Issues

1. **Watchdog not available**: Ensure `app._watchdog` is set and started
2. **Subscription failures**: Check that watchdog is running before subscribing sessions
3. **Database save failures**: Verify Parse gateway is configured and accessible
4. **Memory issues**: Lower `MAX_SESSIONS` if experiencing memory pressure

### Debug Logging

Enable debug logging to see detailed watchdog operations:

```python
import logging
logging.getLogger().setLevel(logging.DEBUG)
``` 