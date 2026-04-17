import asyncio, logging
from typing import Dict, Optional, Any, List, Callable, Union
from utils.features.status_codes import StatusCode
from utils.scenario_object import ScenarioObject
from utils.features.logger import setup_logger

logger = setup_logger(__name__)

class WatchdogSubscription:
    """
    Represents a single watchdog subscription with its check function and configuration.
    """
    
    def __init__(self, 
                 subscription_id: str,
                 target_object: Any,
                 check_function: Callable,
                 check_interval: int = 30,
                 max_failures: int = 3,
                 failure_callback: Optional[Callable] = None,
                 success_callback: Optional[Callable] = None,
                 metadata: Optional[Dict[str, Any]] = None):
        """
        Initialize a watchdog subscription.
        
        Args:
            subscription_id: Unique identifier for this subscription
            target_object: The object being monitored
            check_function: Function to call for health check (can be sync or async)
            check_interval: Time in seconds between checks
            max_failures: Maximum consecutive failures before triggering failure callback
            failure_callback: Function to call when max failures reached
            success_callback: Function to call on successful check
            metadata: Additional data associated with this subscription
        """
        self.subscription_id = subscription_id
        self.target_object = target_object
        self.check_function = check_function
        self.check_interval = check_interval
        self.max_failures = max_failures
        self.failure_callback = failure_callback
        self.success_callback = success_callback
        self.metadata = metadata or {}
        
        # State tracking
        self.last_check_time = 0.0
        self.last_success_time = 0.0
        self.consecutive_failures = 0
        self.total_checks = 0
        self.total_failures = 0
        self.is_active = True
        self.created_at = asyncio.get_event_loop().time()


class ScenarioWatchdog:
    """
    A generalized watchdog class that monitors any objects with customizable check functions.
    """
    
    def __init__(self, app: Optional[Any] = None, default_check_interval: int = 30):
        """
        Initialize the watchdog.
        
        Args:
            app: Reference to the main application
            default_check_interval: Default time in seconds between checks
        """
        self.app = app
        self.default_check_interval = default_check_interval
        self._subscriptions: Dict[str, WatchdogSubscription] = {}
        self._watchdog_task: Optional[asyncio.Future] = None
        self._running = False

    async def start(self) -> int:
        """
        Start the watchdog monitoring.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if self._watchdog_task is not None:
                logger.warning("Watchdog is already running")
                return StatusCode.FAILURE
            
            # Force the monitoring task to run in the SocketServer's event loop to ensure execution
            if hasattr(self.app, '_socket_server') and self.app._socket_server:
                # Use SocketServer's event loop - it's actively running
                socket_loop = self.app._ensure_secondary_loop()
                future = self.app._create_task(self._monitor_subscriptions(), return_result=False, event_loop=socket_loop)
                task = future  # future acts like a task for our purposes
                logger.debug(f"Created watchdog task in SocketServer event loop: {task}")
            else:
                # Fallback to background task if no socket server
                task = self.app.create_background_task(self._monitor_subscriptions(), name="watchdog_monitor")
                logger.debug(f"Created watchdog task as background task: {task}")
        
            if task is None:
                logger.error("Failed to create watchdog task: task creation returned None")
                return StatusCode.FAILURE
            elif isinstance(task, (asyncio.Future, asyncio.Task)) or hasattr(task, 'cancel'):
                self._watchdog_task = task
                logger.info("Watchdog started successfully")
                return StatusCode.SUCCESS
            else:
                logger.error(f"Failed to create watchdog task: task creation returned {type(task)} instead of Future/Task")
                return StatusCode.FAILURE
            
        except Exception as e:
            logger.error(f"Failed to start watchdog: {str(e)}")
            return StatusCode.FAILURE
            
    async def stop(self) -> int:
        """
        Stop the watchdog monitoring.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if self._watchdog_task is not None:
                self._running = False
                self._watchdog_task.cancel()
                self._watchdog_task = None
                    
                logger.info("Watchdog stopped successfully")
                return StatusCode.SUCCESS
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to stop watchdog: {str(e)}")
            return StatusCode.FAILURE

    async def subscribe(self, 
                  subscription_id: str,
                  target_object: Any,
                  check_function: Callable,
                  check_interval: Optional[int] = None,
                  max_failures: int = 3,
                  failure_callback: Optional[Callable] = None,
                  success_callback: Optional[Callable] = None,
                  metadata: Optional[Dict[str, Any]] = None) -> int:
        """
        Subscribe an object to cyclic monitoring.
        
        Args:
            subscription_id: Unique identifier for this subscription
            target_object: The object being monitored
            check_function: Function to call for health check
            check_interval: Time in seconds between checks (uses default if None)
            max_failures: Maximum consecutive failures before triggering failure callback
            failure_callback: Function to call when max failures reached
            success_callback: Function to call on successful check
            metadata: Additional data associated with this subscription
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if subscription_id in self._subscriptions:
                logger.warning(f"Subscription {subscription_id} already exists")
                return StatusCode.FAILURE
            
            subscription = WatchdogSubscription(
                subscription_id=subscription_id,
                target_object=target_object,
                check_function=check_function,
                check_interval=check_interval or self.default_check_interval,
                max_failures=max_failures,
                failure_callback=failure_callback,
                success_callback=success_callback,
                metadata=metadata
            )
            
            self._subscriptions[subscription_id] = subscription
            
            # Start watchdog if not running and we have subscriptions
            if self._watchdog_task is None and len(self._subscriptions) > 0:
                await self.start()

            logger.info(f"Added subscription: {subscription_id}")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to add subscription {subscription_id}: {str(e)}")
            return StatusCode.FAILURE

    async def unsubscribe(self, subscription_id: str) -> int:
        """
        Remove a subscription from monitoring.
        
        Args:
            subscription_id: ID of the subscription to remove
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if subscription_id in self._subscriptions:
                del self._subscriptions[subscription_id]
                logger.info(f"Removed subscription: {subscription_id}")
            else:
                logger.warning(f"Subscription {subscription_id} not found")
                return StatusCode.FAILURE
            
            # Stop watchdog if no more subscriptions
            if self._watchdog_task is not None and len(self._subscriptions) == 0:
                await self.stop()
                
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to remove subscription {subscription_id}: {str(e)}")
            return StatusCode.FAILURE

    async def pause_subscription(self, subscription_id: str) -> int:
        """
        Pause a subscription without removing it.
        
        Args:
            subscription_id: ID of the subscription to pause
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if subscription_id in self._subscriptions:
                self._subscriptions[subscription_id].is_active = False
                logger.info(f"Paused subscription: {subscription_id}")
                return StatusCode.SUCCESS
            else:
                logger.warning(f"Subscription {subscription_id} not found")
                return StatusCode.FAILURE
                
        except Exception as e:
            logger.error(f"Failed to pause subscription {subscription_id}: {str(e)}")
            return StatusCode.FAILURE

    async def resume_subscription(self, subscription_id: str) -> int:
        """
        Resume a paused subscription.
        
        Args:
            subscription_id: ID of the subscription to resume
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            if subscription_id in self._subscriptions:
                self._subscriptions[subscription_id].is_active = True
                logger.info(f"Resumed subscription: {subscription_id}")
                return StatusCode.SUCCESS
            else:
                logger.warning(f"Subscription {subscription_id} not found")
                return StatusCode.FAILURE
                
        except Exception as e:
            logger.error(f"Failed to resume subscription {subscription_id}: {str(e)}")
            return StatusCode.FAILURE

    async def get_subscription_status(self, subscription_id: str) -> Optional[Dict[str, Any]]:
        """
        Get the status of a specific subscription.
        
        Args:
            subscription_id: ID of the subscription
            
        Returns:
            Dict with subscription status information or None if not found
        """
        try:
            if subscription_id not in self._subscriptions:
                return None
                
            sub = self._subscriptions[subscription_id]
            current_time = asyncio.get_event_loop().time()
            
            return {
                "subscription_id": sub.subscription_id,
                "is_active": sub.is_active,
                "check_interval": sub.check_interval,
                "last_check_time": sub.last_check_time,
                "last_success_time": sub.last_success_time,
                "consecutive_failures": sub.consecutive_failures,
                "total_checks": sub.total_checks,
                "total_failures": sub.total_failures,
                "uptime_seconds": current_time - sub.created_at,
                "time_since_last_check": current_time - sub.last_check_time if sub.last_check_time > 0 else None,
                "time_since_last_success": current_time - sub.last_success_time if sub.last_success_time > 0 else None,
                "target_object_type": type(sub.target_object).__name__,
                "metadata": sub.metadata
            }
            
        except Exception as e:
            logger.error(f"Failed to get subscription status for {subscription_id}: {str(e)}")
            return None

    async def get_all_subscriptions_status(self) -> Dict[str, Dict[str, Any]]:
        """
        Get the status of all subscriptions.
        
        Returns:
            Dict mapping subscription IDs to their status information
        """
        status_dict = {}
        for subscription_id in self._subscriptions:
            status = await self.get_subscription_status(subscription_id)
            if status:
                status_dict[subscription_id] = status
        return status_dict

    async def clear_subscriptions(self) -> int:
        """
        Clear all active subscriptions.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            self._subscriptions.clear()
            logger.info("Cleared all subscriptions")
            
            # Stop watchdog if running
            if self._watchdog_task is not None:
                await self.stop()
                
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to clear subscriptions: {str(e)}")
            return StatusCode.FAILURE

    async def _monitor_subscriptions(self) -> None:
        """
        Monitor all active subscriptions and perform their checks.
        """
        try:
            self._running = True
            logger.info("Started watchdog monitoring")
            
            while self._running:
                current_time = asyncio.get_event_loop().time()
                
                # Check each subscription
                for subscription_id, subscription in self._subscriptions.items():
                    if not subscription.is_active:
                        continue
                        
                    # Check if it's time for a check
                    time_since_last_check = current_time - subscription.last_check_time
                    if time_since_last_check >= subscription.check_interval:
                        await self._perform_check(subscription)
                
                # Sleep for a short interval before next iteration
                # Sleep for the shorter of:
                # 1. 1 second maximum
                # 2. One tenth of the default check interval
                # This ensures we don't sleep too long between checks while also not overwhelming the system
                await asyncio.sleep(min(1.0, self.default_check_interval / 10.0))
                
        except asyncio.CancelledError:
            logger.info("Watchdog monitoring cancelled")
        except Exception as e:
            logger.error(f"Error in watchdog monitoring: {str(e)}")
        finally:
            self._running = False
            self._watchdog_task = None
            logger.info("Stopped watchdog monitoring")

    async def _perform_check(self, subscription: WatchdogSubscription) -> None:
        """
        Perform a health check for a specific subscription.
        
        Args:
            subscription: The subscription to check
        """
        try:
            current_time = asyncio.get_event_loop().time()
            subscription.last_check_time = current_time
            subscription.total_checks += 1
            
            # Execute the check function
            if asyncio.iscoroutinefunction(subscription.check_function):
                result = await subscription.check_function()
            else:
                result = subscription.check_function()
            
            # Interpret the result (True/SUCCESS = healthy, False/FAILURE = unhealthy)
            is_healthy = (
                result is True or 
                result == StatusCode.SUCCESS or 
                (isinstance(result, dict) and result.get('status') == 'success')
            )
            
            if is_healthy:
                # Success
                subscription.last_success_time = current_time
                subscription.consecutive_failures = 0
                
                # Call success callback if provided
                if subscription.success_callback:
                    try:
                        if asyncio.iscoroutinefunction(subscription.success_callback):
                            await subscription.success_callback(subscription, result)
                        else:
                            subscription.success_callback(subscription, result)
                    except Exception as e:
                        logger.error(f"Error in success callback for {subscription.subscription_id}: {str(e)}")
                        
                logger.debug(f"Check passed for subscription: {subscription.subscription_id}")
                
            else:
                # Failure
                subscription.consecutive_failures += 1
                subscription.total_failures += 1
                
                logger.warning(f"Check failed for subscription: {subscription.subscription_id} "
                             f"(consecutive failures: {subscription.consecutive_failures})")
                
                # Check if we've reached max failures
                if subscription.consecutive_failures >= subscription.max_failures:
                    logger.error(f"Subscription {subscription.subscription_id} reached max failures "
                               f"({subscription.max_failures})")
                    
                    # Call failure callback if provided
                    if subscription.failure_callback:
                        try:
                            if asyncio.iscoroutinefunction(subscription.failure_callback):
                                await subscription.failure_callback(subscription, result)
                            else:
                                subscription.failure_callback(subscription, result)
                        except Exception as e:
                            logger.error(f"Error in failure callback for {subscription.subscription_id}: {str(e)}")
                    
                    # Optionally pause the subscription to prevent spam
                    # subscription.is_active = False
                    
        except Exception as e:
            logger.error(f"Error performing check for subscription {subscription.subscription_id}: {str(e)}")
            subscription.consecutive_failures += 1
            subscription.total_failures += 1

    # Legacy methods for backward compatibility with remote monitoring
    @staticmethod
    def split_uri(remote_uri: str) -> tuple:
        """Split a remote URI into object ID and endpoint."""
        if "@" in remote_uri:
            remote_uri_split = remote_uri.split("@")
            return remote_uri_split[0], remote_uri_split[1]
        else:
            return None, None

    async def add_remote_subscription(self, remote_uri: str) -> int:
        """
        Legacy method for backward compatibility with remote monitoring.
        
        Args:
            remote_uri: URI of the remote object (format: obj_id@endpoint)
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            obj_id, endpoint = self.split_uri(remote_uri)
            if not obj_id or not endpoint:
                return StatusCode.FAILURE
            
            # Create a check function for remote object monitoring
            async def remote_check():
                try:
                    sc_obj = self._subscriptions[f"remote_{obj_id}_{endpoint}"].target_object
                    result = await sc_obj.async_call("get_missing_objects", [obj_id])
                    return len(result) == 0  # True if no missing objects
                except Exception as e:
                    logger.error(f"Remote check failed for {remote_uri}: {str(e)}")
                    return False
            
            # Subscribe using the new system
            subscription_id = f"remote_{obj_id}_{endpoint}"
            return await self.subscribe(
                subscription_id=subscription_id,
                target_object=ScenarioObject(app=self.app, uri=f"scenario_app@{endpoint}"),
                check_function=remote_check,
                check_interval=self.default_check_interval,
                metadata={"type": "remote", "uri": remote_uri, "obj_id": obj_id, "endpoint": endpoint}
            )
            
        except Exception as e:
            logger.error(f"Failed to add remote subscription: {str(e)}")
            return StatusCode.FAILURE

    async def remove_remote_subscription(self, remote_uri: str) -> int:
        """
        Legacy method for backward compatibility with remote monitoring.
        
        Args:
            remote_uri: URI of the remote object
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            obj_id, endpoint = self.split_uri(remote_uri)
            if not obj_id or not endpoint:
                return StatusCode.FAILURE
                
            subscription_id = f"remote_{obj_id}_{endpoint}"
            return await self.unsubscribe(subscription_id)
            
        except Exception as e:
            logger.error(f"Failed to remove remote subscription: {str(e)}")
            return StatusCode.FAILURE

    