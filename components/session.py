import asyncio
import datetime
import uuid
import sys
import os
from typing import Dict, Any, Optional, List
from enum import Enum

# Add the scenario_async path to import BasicComponent
from components.basic_component import BasicComponent
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger

logger = setup_logger(__name__)

class SessionStatus(Enum):
    """Session status enumeration"""
    ACTIVE = "active"
    EXPIRED = "expired"
    TERMINATED = "terminated"
    INVALID = "invalid"

class Session(BasicComponent):
    """
    Represents a web session with user authentication, data storage, and lifecycle management.
    Inherits from BasicComponent to integrate with the scenario framework.
    """
    
    # Class attribute to define maximum number of active sessions
    MAX_SESSIONS = 100
    
    def __init__(self, app=None, _id: Optional[str] = None, description: Optional[str] = None,
                 title: Optional[str] = None, user_id: Optional[str] = None, 
                 session_data: Optional[Dict[str, Any]] = None,
                 timeout_minutes: int = 30, max_idle_minutes: int = 15, update_real_db: bool = False, **kwargs):
        """
        Initialize a new session.
        
        Args:
            app: Parent application instance
            _id: Unique identifier for the session element
            description: Session description
            title: Session title
            user_id: ID of the authenticated user (None for anonymous sessions)
            session_data: Initial session data
            timeout_minutes: Total session timeout in minutes
            max_idle_minutes: Maximum idle time before session expires
            **kwargs: Additional arguments passed to BasicComponent
        """
        # Generate session ID if not provided
        self.session_id = _id or str(uuid.uuid4())
        
        # Initialize BasicComponent
        super().__init__(
            app=app, 
            _id=self.session_id, 
            description=description or "Web session component",
            title=title or f"Session-{self.session_id[:8]}",
            update_real_db=update_real_db,
            **kwargs
        )
        
        # Initialize last_update attribute expected by ScenarioBasic
        self.last_update = datetime.datetime.now()
        
        # Override type and sub_type for sessions
        self.type = "session"
        self.sub_type = "basic_session"
        self.html = "session.html"
        self.img = "user.png"
        
        if self.app is not None:
            self.app.add_object(obj=self, obj_type="session")
        
        self.user_id = user_id
        self.created_at = datetime.datetime.now()
        self.last_accessed = datetime.datetime.now()
        self.expires_at = self.created_at + datetime.timedelta(minutes=timeout_minutes)
        self.max_idle_minutes = max_idle_minutes
        self.session_status = SessionStatus.ACTIVE
        
        # Session data storage
        self.session_data: Dict[str, Any] = session_data or {}
        
        # Authentication and security
        self.is_authenticated = user_id is not None
        self.ip_address: Optional[str] = None
        self.user_agent: Optional[str] = None
        self.csrf_token: Optional[str] = None
        
        # Activity tracking
        self.session_actions: List[Dict[str, Any]] = []
        
        # Preferences and settings
        self.language = "en"
        self.timezone = "UTC"
        self.preferences: Dict[str, Any] = {}
        
        # Add session-specific actions
        self._add_action(method=self.terminate_session, title="terminate", description="Terminate session")
        self._add_action(method=self.refresh_session, title="refresh", description="Refresh session")
        self._add_action(method=self.get_session_info, title="info", description="Get session information")
        self._add_action(method=self.calculate_session_metrics, title="metrics", description="Calculate session metrics")
        self._add_action(method=self.end_session, title="end", description="End session gracefully")
        self._add_action(method=self.subscribe_to_watchdog, title="watchdog_subscribe", description="Subscribe to watchdog monitoring")
        self._add_action(method=self.unsubscribe_from_watchdog, title="watchdog_unsubscribe", description="Unsubscribe from watchdog monitoring")
        self._add_action(method=self.get_watchdog_subscription_status, title="watchdog_status", description="Get watchdog subscription status")
        
        # Add session-specific state indicators
        self._setup_session_state_indicators()
    
    def _setup_session_state_indicators(self):
        """Set up session-specific state indicators."""
        session_indicators = [
            ("session_status", "session_status", self.session_status.value),
            ("authenticated", "authenticated", self.is_authenticated),
            ("user_id", "user_id", self.user_id or "anonymous"),
            ("expires_at", "expires_at", self.expires_at.isoformat()),
            ("last_accessed", "last_accessed", self.last_accessed.isoformat()),
            ("watchdog_subscribed", "watchdog_subscribed", self._is_subscribed_to_watchdog()),
            ("active_sessions_count", "active_sessions_count", self._count_active_sessions())
        ]

        for _id, title, value in session_indicators:
            if _id in self.state_indicators:
                self.state_indicators[_id]["value"] = value
            else:
                self.state_indicators[_id] = {"value": value, "title": title}
    
    async def update(self) -> int:
        """Update session and component state indicators."""
        try:
            self._setup_session_state_indicators()
            return await super().update()
        except Exception as e:
            logger.error(f"Failed to update session {self.id}: {str(e)}")
            return StatusCode.FAILURE
    
    def get_parse_data(self) -> Dict[str, Any]:
        """Get data attributes for Parse (extends BasicComponent)."""
        result = super().get_parse_data()
        
        # Add session-specific data
        result.update({
            "session_id": self.session_id,
            "user_id": self.user_id,
            "created_at": self.created_at.isoformat(),
            "last_accessed": self.last_accessed.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "session_status": self.session_status.value,
            "is_authenticated": self.is_authenticated,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "language": self.language,
            "timezone": self.timezone,
            "session_data_keys": list(self.session_data.keys()),
            "preferences_keys": list(self.preferences.keys()),
            "actions_count": len(self.session_actions),
            "duration_seconds": self.get_duration().total_seconds(),
            "time_until_expiry_seconds": self.time_until_expiry().total_seconds() if self.time_until_expiry() else None,
            "watchdog_subscribed": self._is_subscribed_to_watchdog(),
            "active_sessions_count": self._count_active_sessions(),
            "max_sessions_limit": self.MAX_SESSIONS
        })
        
        return result
    
    # Session-specific methods (not inherited from parent classes)
    
    def authenticate(self, user_id: str) -> bool:
        """
        Authenticate a user for this session.
        
        Args:
            user_id: ID of the user to authenticate
            
        Returns:
            bool: True if authentication successful
        """
        try:
            if self.is_valid():
                self.user_id = user_id
                self.is_authenticated = True
                self.touch()
                logger.info(f"User {user_id} authenticated for session {self.session_id}")
                return True
            return False
        except Exception as e:
            logger.error(f"Authentication failed for session {self.session_id}: {str(e)}")
            return False
    
    def logout(self) -> bool:
        """
        Log out the current user.
        
        Returns:
            bool: True if logout successful
        """
        try:
            if self.is_authenticated:
                logger.info(f"User {self.user_id} logged out from session {self.session_id}")
                self.user_id = None
                self.is_authenticated = False
                self.clear_session_data()
                self.touch()
                return True
            return False
        except Exception as e:
            logger.error(f"Logout failed for session {self.session_id}: {str(e)}")
            return False
    
    def is_valid(self) -> bool:
        """
        Check if the session is valid (not expired and not terminated).
        
        Returns:
            bool: True if session is valid
        """
        if self.session_status in [SessionStatus.EXPIRED, SessionStatus.TERMINATED, SessionStatus.INVALID]:
            return False
        
        now = datetime.datetime.now()
        
        # Check if session has expired
        if now > self.expires_at:
            self.session_status = SessionStatus.EXPIRED
            return False
        
        # Check if session has been idle too long
        idle_time = now - self.last_accessed
        if idle_time.total_seconds() > (self.max_idle_minutes * 60):
            self.session_status = SessionStatus.EXPIRED
            return False
        
        return True
    
    def touch(self) -> None:
        """
        Update the last accessed time and refresh session validity.
        """
        if self.is_valid():
            self.last_accessed = datetime.datetime.now()
    
    def refresh_session(self, extend_minutes: int = 30) -> bool:
        """
        Refresh the session by extending its expiry time.
        
        Args:
            extend_minutes: Minutes to extend the session
            
        Returns:
            bool: True if session was refreshed
        """
        try:
            if self.is_valid():
                self.expires_at = datetime.datetime.now() + datetime.timedelta(minutes=extend_minutes)
                self.touch()
                logger.info(f"Session {self.session_id} refreshed, new expiry: {self.expires_at}")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to refresh session {self.session_id}: {str(e)}")
            return False
    
    def terminate_session(self) -> bool:
        """
        Terminate the session immediately.
        
        Returns:
            bool: True if session was terminated
        """
        try:
            self.session_status = SessionStatus.TERMINATED
            logger.info(f"Session {self.session_id} terminated")
            return True
        except Exception as e:
            logger.error(f"Failed to terminate session {self.session_id}: {str(e)}")
            return False
    
    def time_until_expiry(self) -> Optional[datetime.timedelta]:
        """
        Get the time until session expiry.
        
        Returns:
            Optional[datetime.timedelta]: Time until expiry, None if expired
        """
        if self.session_status == SessionStatus.EXPIRED:
            return None
        
        now = datetime.datetime.now()
        if now >= self.expires_at:
            return datetime.timedelta(0)
        
        return self.expires_at - now
    
    def get_session_info(self) -> Dict[str, Any]:
        """
        Get comprehensive session information.

        Returns:
            Dict[str, Any]: Session information dictionary
        """
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "session_status": self.session_status.value,
            "is_authenticated": self.is_authenticated,
            "created_at": self.created_at.isoformat(),
            "last_accessed": self.last_accessed.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "language": self.language,
            "timezone": self.timezone,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
        }
    
    def set_security_info(self, ip_address: Optional[str] = None, 
                         user_agent: Optional[str] = None) -> None:
        """
        Set security information for the session.
        
        Args:
            ip_address: Client IP address
            user_agent: Client user agent string
        """
        if ip_address:
            self.ip_address = ip_address
        if user_agent:
            self.user_agent = user_agent
        self.touch()
    
    def generate_csrf_token(self) -> str:
        """
        Generate a new CSRF token for the session.
        
        Returns:
            str: CSRF token
        """
        self.csrf_token = str(uuid.uuid4())
        self.touch()
        return self.csrf_token
    
    def validate_csrf_token(self, token: str) -> bool:
        """
        Validate a CSRF token against the session.
        
        Args:
            token: CSRF token to validate
            
        Returns:
            bool: True if token is valid, False otherwise
        """
        return self.csrf_token is not None and self.csrf_token == token
    
    def set_session_data(self, key: str, value: Any) -> None:
        """
        Set session data.
        
        Args:
            key: Data key
            value: Data value
        """
        self.session_data[key] = value
        self.touch()
    
    def get_session_data(self, key: str, default: Any = None) -> Any:
        """
        Get session data.
        
        Args:
            key: Data key
            default: Default value if key not found
            
        Returns:
            Any: Data value or default
        """
        self.touch()
        return self.session_data.get(key, default)
    
    def remove_session_data(self, key: str) -> bool:
        """
        Remove session data.
        
        Args:
            key: Data key to remove
            
        Returns:
            bool: True if key was removed, False if not found
        """
        if key in self.session_data:
            del self.session_data[key]
            self.touch()
            return True
        return False
    
    def clear_session_data(self) -> None:
        """
        Clear all session data.
        """
        self.session_data.clear()
        self.touch()
    
    def log_action(self, action_type: str, data: Optional[Dict[str, Any]] = None) -> None:
        """
        Log a user action.
        
        Args:
            action_type: Type of action performed
            data: Additional action data
        """
        action = {
            "timestamp": datetime.datetime.now(),
            "type": action_type,
            "data": data or {}
        }
        self.session_actions.append(action)
        self.touch()
        
        # Keep only last 100 actions
        if len(self.session_actions) > 100:
            self.session_actions = self.session_actions[-100:]
    
    def set_preference(self, key: str, value: Any) -> None:
        """
        Set a user preference.
        
        Args:
            key: Preference key
            value: Preference value
        """
        self.preferences[key] = value
        self.touch()
    
    def get_preference(self, key: str, default: Any = None) -> Any:
        """
        Get a user preference.
        
        Args:
            key: Preference key
            default: Default value if key not found
            
        Returns:
            Any: Preference value or default
        """
        return self.preferences.get(key, default)
    
    def set_language(self, language: str) -> None:
        """
        Set the session language.
        
        Args:
            language: Language code (e.g., 'en', 'de', 'fr')
        """
        self.language = language
        self.lang = language  # Also set the BasicComponent lang attribute if it exists
        self.touch()
    
    def set_timezone(self, timezone: str) -> None:
        """
        Set the session timezone.
        
        Args:
            timezone: Timezone string (e.g., 'UTC', 'America/New_York')
        """
        self.timezone = timezone
        self.touch()
    
    def calculate_session_metrics(self) -> Dict[str, Any]:
        """
        Calculate basic session metrics.
        
        Returns:
            Dict[str, Any]: Session metrics
        """
        duration = self.get_duration()
        
        # Calculate actions per minute
        actions_per_minute = 0.0
        if duration.total_seconds() > 0:
            actions_per_minute = len(self.session_actions) / (duration.total_seconds() / 60)
        
        return {
            "session_duration_seconds": duration.total_seconds(),
            "actions_count": len(self.session_actions),
            "actions_per_minute": actions_per_minute,
            "is_authenticated": self.is_authenticated,
            "session_status": self.session_status.value,
            "created_at": self.created_at.isoformat(),
            "last_accessed": self.last_accessed.isoformat(),
            "expires_at": self.expires_at.isoformat()
        }
    
    def end_session(self) -> None:
        """
        End the session gracefully.
        """
        self.session_status = SessionStatus.TERMINATED
        self.terminate_session()
    
    def get_duration(self) -> datetime.timedelta:
        """
        Get the total session duration.
        
        Returns:
            datetime.timedelta: Session duration
        """
        return self.last_accessed - self.created_at

    # ScenarioWatchdog Integration Methods
    
    def subscribe_to_watchdog(self, watchdog_app=None) -> int:
        """
        Subscribe to ScenarioWatchdog for session management.

        Args:
            watchdog_app: Optional watchdog application instance

        Returns:
            int: StatusCode indicating success or failure
        """
        import inspect
        try:
            # Use provided watchdog or try to get from app
            if watchdog_app is None and self.app is not None:
                watchdog_app = getattr(self.app, '_watchdog', None)

            if watchdog_app is None:
                logger.warning(f"No watchdog available for session {self.session_id}")
                return StatusCode.FAILURE

            # Create subscription ID
            subscription_id = f"session_{self.session_id}"

            # Subscribe with correct parameters
            result = watchdog_app.subscribe(
                subscription_id=subscription_id,
                target_object=self,
                check_function=self._session_health_check,
                check_interval=60,
                max_failures=3,
                failure_callback=self._on_session_check_failure,
                success_callback=self._on_session_check_success,
                metadata={
                    "session_id": self.session_id,
                    "user_id": self.user_id,
                    "session_type": "basic_session"
                }
            )

            # Handle case where subscribe is async (returns coroutine)
            if inspect.iscoroutine(result):
                event_loop = getattr(self.app, '_event_loop', None)
                if event_loop is not None and event_loop.is_running():
                    future = asyncio.run_coroutine_threadsafe(result, event_loop)
                    result = future.result(timeout=5)
                else:
                    result = asyncio.run(result)

            if result == StatusCode.SUCCESS:
                logger.info(f"Session {self.session_id} subscribed to watchdog")

            return result

        except Exception as e:
            logger.error(f"Failed to subscribe session {self.session_id} to watchdog: {str(e)}")
            return StatusCode.FAILURE
    
    def unsubscribe_from_watchdog(self, watchdog_app=None) -> int:
        """
        Unsubscribe from ScenarioWatchdog.

        Args:
            watchdog_app: Optional watchdog application instance

        Returns:
            int: StatusCode indicating success or failure
        """
        import inspect
        try:
            # Use provided watchdog or try to get from app
            if watchdog_app is None and self.app is not None:
                watchdog_app = getattr(self.app, '_watchdog', None)

            if watchdog_app is None:
                logger.warning(f"No watchdog available for session {self.session_id}")
                return StatusCode.FAILURE

            # Create subscription ID
            subscription_id = f"session_{self.session_id}"

            # Unsubscribe from watchdog
            result = watchdog_app.unsubscribe(subscription_id=subscription_id)

            # Handle case where unsubscribe is async (returns coroutine)
            if inspect.iscoroutine(result):
                event_loop = getattr(self.app, '_event_loop', None)
                if event_loop is not None and event_loop.is_running():
                    future = asyncio.run_coroutine_threadsafe(result, event_loop)
                    result = future.result(timeout=5)
                else:
                    result = asyncio.run(result)

            if result == StatusCode.SUCCESS:
                logger.info(f"Session {self.session_id} unsubscribed from watchdog")

            return result

        except Exception as e:
            logger.error(f"Failed to unsubscribe session {self.session_id} from watchdog: {str(e)}")
            return StatusCode.FAILURE
    
    def _is_subscribed_to_watchdog(self) -> bool:
        """
        Check if this session is subscribed to the watchdog.

        Returns:
            bool: True if subscribed to watchdog
        """
        import inspect
        try:
            if self.app is None:
                return False

            watchdog_app = getattr(self.app, '_watchdog', None)
            if watchdog_app is None:
                return False

            # Check if our subscription exists
            subscription_id = f"session_{self.session_id}"
            status = watchdog_app.get_subscription_status(subscription_id)

            # Handle case where get_subscription_status is async (returns coroutine)
            if inspect.iscoroutine(status):
                event_loop = getattr(self.app, '_event_loop', None)
                if event_loop is not None and event_loop.is_running():
                    future = asyncio.run_coroutine_threadsafe(status, event_loop)
                    status = future.result(timeout=5)
                else:
                    status = asyncio.run(status)

            return status is not None and status.get("is_active", False)

        except Exception as e:
            logger.error(f"Error checking watchdog subscription for session {self.session_id}: {str(e)}")
            return False
    
    def get_watchdog_subscription_status(self) -> Dict[str, Any]:
        """
        Get the current watchdog subscription status.
        
        Returns:
            Dict[str, Any]: Subscription status information
        """
        base_status = {
            "subscribed": self._is_subscribed_to_watchdog(),
            "session_id": self.session_id,
            "max_sessions": self.MAX_SESSIONS,
            "current_active_sessions": self._count_active_sessions(),
            "session_valid": self.is_valid(),
            "session_status": self.session_status.value
        }
        
        # Add detailed watchdog status if subscribed
        if base_status["subscribed"]:
            try:
                watchdog_app = getattr(self.app, '_watchdog', None)
                if watchdog_app:
                    subscription_id = f"session_{self.session_id}"
                    detailed_status = watchdog_app.get_subscription_status(subscription_id)
                    if detailed_status:
                        base_status.update(detailed_status)
            except Exception as e:
                logger.error(f"Error getting detailed watchdog status: {str(e)}")
        
        return base_status
    
    def _session_health_check(self) -> bool:
        """
        Health check function called by the watchdog.
        
        Returns:
            bool: True if session is healthy, False otherwise
        """
        try:
            # Check if session is valid
            is_valid = self.is_valid()
            
            # Count active sessions in the app
            active_count = self._count_active_sessions()
            
            # Log the check
            logger.debug(f"Session health check for {self.session_id}: valid={is_valid}, active_count={active_count}")
            
            # Trigger session management logic
            self._perform_session_check()
            
            # Return health status (session is healthy if valid and within limits)
            return is_valid and active_count <= self.MAX_SESSIONS
            
        except Exception as e:
            logger.error(f"Error in session health check for {self.session_id}: {str(e)}")
            return False
    
    def _on_session_check_success(self, subscription_id: str) -> None:
        """
        Callback function called when session check succeeds.
        
        Args:
            subscription_id: The subscription ID that succeeded
        """
        try:
            logger.debug(f"Session check succeeded for {self.session_id}")
            # Update last accessed time
            self.touch()
        except Exception as e:
            logger.error(f"Error in session check success callback: {str(e)}")
    
    def _on_session_check_failure(self, subscription_id: str) -> None:
        """
        Callback function called when session check fails repeatedly.
        
        Args:
            subscription_id: The subscription ID that failed
        """
        try:
            logger.warning(f"Session check failed repeatedly for {self.session_id}")
            
            # If session is invalid, clean it up
            if not self.is_valid():
                logger.info(f"Cleaning up invalid session {self.session_id}")
                self._delete_session()
                
                # Unsubscribe from watchdog since session is being deleted
                self.unsubscribe_from_watchdog()
                
        except Exception as e:
            logger.error(f"Error in session check failure callback: {str(e)}")
    
    def _perform_session_check(self) -> int:
        """
        Perform session validity check and handle cleanup if needed.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            logger.debug(f"Performing session check for {self.session_id}")
            
            # Check if session is valid
            is_valid = self.is_valid()
            
            # Count active sessions in the app
            active_count = self._count_active_sessions()
            
            # Handle session cleanup based on validity and count
            return self._handle_session_cleanup(is_valid, active_count)
            
        except Exception as e:
            logger.error(f"Error in session check for {self.session_id}: {str(e)}")
            return StatusCode.FAILURE
    
    def _handle_session_cleanup(self, is_valid: bool, active_count: int) -> int:
        """
        Handle session cleanup based on validity and active session count.
        
        Args:
            is_valid: Whether this session is valid
            active_count: Number of active sessions
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Rule 1: Always delete invalid sessions
            if not is_valid:
                logger.info(f"Deleting invalid session {self.session_id}")
                return self._delete_session()
            
            # Rule 2: If max sessions exceeded, save valid sessions to database
            if active_count > self.MAX_SESSIONS:
                logger.info(f"Max sessions ({self.MAX_SESSIONS}) exceeded ({active_count}). Saving session {self.session_id} to database")
                return self._save_session_to_database()
            
            # Session is valid and within limits
            logger.debug(f"Session {self.session_id} is valid and within limits")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Error in session cleanup for {self.session_id}: {str(e)}")
            return StatusCode.FAILURE
    
    def _count_active_sessions(self) -> int:
        """
        Count the number of active sessions in the application.

        Returns:
            int: Number of active sessions
        """
        try:
            if self.app is None:
                return 0

            # Get all session objects from the app
            sessions = []

            # Try different ways to get sessions depending on app structure
            if hasattr(self.app, 'get_all_objects'):
                result = self.app.get_all_objects(obj_type="session")
                # Handle case where get_all_objects is async (returns coroutine)
                import inspect
                if inspect.iscoroutine(result):
                    result.close()
                    return 0
                sessions = result

            # Count valid sessions
            active_count = 0
            for session in sessions:
                if hasattr(session, 'is_valid') and session.is_valid():
                    active_count += 1

            return active_count

        except Exception as e:
            logger.error(f"Error counting active sessions: {str(e)}")
            return 0
    
    def _save_session_to_database(self) -> int:
        """
        Save session to database and remove from memory.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Save to Parse database if available
            if self.app and hasattr(self.app, 'get_live_db_gateway'):
                parse_gateway = self.app._create_task(self.app.get_live_db_gateway(), return_result=True)
                if parse_gateway:
                    session_data = self.get_parse_data()
                    # Use create_task to run async operation
                    self.create_task(parse_gateway.update_parse_data(data=session_data), return_result=False)
                    logger.info(f"Session {self.session_id} saved to database")
            
            # Remove from application memory
            return self._remove_session_from_memory()
            
        except Exception as e:
            logger.error(f"Error saving session {self.session_id} to database: {str(e)}")
            return StatusCode.FAILURE
    
    def _remove_session_from_memory(self) -> int:
        """
        Remove session from application memory.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if self.app is None:
                return StatusCode.SUCCESS
            
            self.destroy() 
            
            logger.info(f"Session {self.session_id} removed from memory")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Error removing session {self.session_id} from memory: {str(e)}")
            return StatusCode.FAILURE
    
    def _delete_session(self) -> int:
        """
        Completely delete an invalid session.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Mark as invalid
            self.session_status = SessionStatus.INVALID
            
            # Clear all session data
            self.clear_session_data()
            self.preferences.clear()
            self.session_actions.clear()
            
            # Remove from memory
            result = self._remove_session_from_memory()
            
            logger.info(f"Invalid session {self.session_id} deleted")
            return result
            
        except Exception as e:
            logger.error(f"Error deleting session {self.session_id}: {str(e)}")
            return StatusCode.FAILURE

    # Override __str__ and __repr__ to provide session-specific information
    def __str__(self) -> str:
        """String representation of the session."""
        return f"Session(id={self.session_id[:8]}, user={self.user_id}, status={self.session_status.value}, component_state={self.state})"
    
    def __repr__(self) -> str:
        """Detailed string representation of the session."""
        return (f"Session(session_id='{self.session_id}', user_id='{self.user_id}', "
                f"session_status={self.session_status.value}, component_state='{self.state}', "
                f"created_at='{self.created_at}', is_authenticated={self.is_authenticated})")
