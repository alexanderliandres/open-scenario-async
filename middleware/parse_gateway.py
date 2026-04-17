import json
import asyncio
import websockets
import aiohttp
from typing import Dict, List, Optional, Any, Callable
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from .basic_middleware import BasicMiddleware

logger = setup_logger(__name__)

class ParseGateway(BasicMiddleware):
    """Gateway for Parse Platform communication, implemented as a scenario middleware."""

    def __init__(self, app=None, _id=None, description=None, title=None,
                 http_url: str = None, ws_url: str = None,
                 app_id: str = None, js_key: str = None,
                 master_key: str = None, interfaces: Dict = None):
        """Initialize Parse Gateway.

        Args:
            app: Parent application instance
            _id: Gateway identifier
            description: Gateway description
            title: Gateway title (used as description if description not provided)
            http_url: Parse Server HTTP URL
            ws_url: Parse Server WebSocket URL
            app_id: Parse Application ID
            js_key: Parse JavaScript Key
            master_key: Parse Master Key (required for schema operations)
            interfaces: Dictionary of interface objects
        """
        try:
            # Parse configuration
            self.http_url = http_url.rstrip('/') if http_url else None
            self.ws_url = ws_url.rstrip('/') if ws_url else None
            self.app_id = app_id
            self.js_key = js_key
            self.master_key = master_key

            # WebSocket state
            self._ws = None
            self._subscriptions = {}
            self._handlers = {}
            self._schema_cache = {}
            self._message_handler_task = None

            self._parse_register = {}

            # Initialize parent class
            super().__init__(
                app=app,
                _id=_id,
                description=description or title or "Parse Gateway",
                interfaces=interfaces,
            )

            # Pre-populate state indicators so updates before _init() completes don't warn
            self.state_indicators.setdefault("connected", {"title": "Connected", "value": False})
            self.state_indicators.setdefault("subscriptions", {"title": "Active Subscriptions", "value": 0})
            self.state_indicators.setdefault("schemas", {"title": "Cached Schemas", "value": 0})

        except Exception as e:
            logger.error(f"Failed to initialize ParseGateway: {str(e)}")

    async def _init(self) -> int:
        """Initialize Parse Gateway."""
        try:
            # Call parent init first
            init_result = await super()._init()
            if init_result != StatusCode.SUCCESS:
                return init_result

            # Add state indicators
            await self.add_state_indicator(_id="connected", title="Connected", value=False)
            await self.add_state_indicator(_id="subscriptions", title="Active Subscriptions", value=0)
            await self.add_state_indicator(_id="schemas", title="Cached Schemas", value=0)

            # Add actions
            await self.add_action(method=self.connect, title="Connect", description="Connect to Parse Server")
            await self.add_action(method=self.disconnect, title="Disconnect", description="Disconnect from Parse Server")

            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to initialize Parse Gateway: {str(e)}")
            return StatusCode.FAILURE

    def get_parse_data(self) -> Dict[str, Any]:
        """Get data attributes for Parse."""
        result = {
            "id": getattr(self, 'id', None),
            "title": getattr(self, 'title', self.description),
            "description": getattr(self, 'description', 'Parse Gateway'),
            "type": getattr(self, 'type', 'middleware'),
            "sub_type": getattr(self, 'sub_type', 'parse_gateway')
        }

        # Add Parse specific data
        result.update({
            "http_url": self.http_url,
            "ws_url": self.ws_url,
            "app_id": self.app_id,
            "connected": self._ws is not None,
            "subscriptions": len(self._subscriptions),
            "schema_cache": list(self._schema_cache.keys()),
            "interface_count": len(self._interfaces)
        })

        return result

    async def update_live_db_data(self, data: Dict = {}) -> Optional[str]:
        """Update Parse data

        Args:
            data: Data to update
        """
        try:
            if data.get("type") == "scenario_app":
                return None

            # Replace id/_id with scenario_id; strip any other underscore-prefixed keys
            # (Parse rejects field names starting with _)
            if 'id' in data:
                data['scenario_id'] = data.pop('id')
            if '_id' in data:
                data.setdefault('scenario_id', data.pop('_id'))
            data = {k: v for k, v in data.items() if not k.startswith('_')}
            parse_id = self._parse_register.get(data.get("uri"))
            parse = await self.app.get_live_db_gateway()

            data["endpoint"] = self.app.endpoint

            api_server_host = self.app._settings.get("rest_api_server_dns", "localhost") if self.app._settings.get("rest_api_server_host") == "0.0.0.0" else self.app._settings.get("rest_api_server_host")
            data["api_url"] = f"http://{api_server_host}:{self.app._settings.get('rest_api_server_port')}"
            if parse is not None:
                if parse_id is None:
                    # Try to get existing object ID first
                    result = await parse.query(data.get("type"), {"where": {"uri": data.get("uri")}})
                    if result and len(result.get("results")) > 0:
                        parse_id = result["results"][0].get('objectId')
                        if parse_id is not None:
                            await parse.update_object(data.get("type"), parse_id, data)
                    else:
                        # Create new object since we don't have an ID yet
                        logger.info(f"Creating new Parse object: {data.get('uri')}")
                        result = await parse.create(data.get("type"), data)
                        if result:
                            parse_id = result.get('objectId')
                else:
                    await parse.update_object(data.get("type"), parse_id, data)

                if parse_id is not None:
                    self._parse_register[data.get("uri")] = parse_id

            return parse_id
        except Exception as e:
            logger.error(f"Failed to update Parse data: {str(e)}")

    async def _cleanup_live_db_entry(self, obj: Any) -> None:
        """Helper method to clean up Parse registry entry for an object

        Args:
            obj: The object to clean up Parse entry for
        """
        try:
            if obj is not None and hasattr(obj, 'get_uri'):
                obj_uri = await obj.get_uri()
                if obj_uri and obj_uri in self._parse_register:
                    parse_id = self._parse_register[obj_uri]

                    # Remove from local registry
                    del self._parse_register[obj_uri]
                    logger.debug(f"Removed Parse registry entry for URI: {obj_uri}")

                    # Optionally delete from Parse server (async operation)
                    if self._parse is not None and hasattr(obj, 'type'):
                        try:
                            await self._delete_live_db_object(obj.type, parse_id)
                        except Exception as e:
                            logger.warning(f"Failed to schedule Parse object deletion for {obj_uri}: {str(e)}")

        except Exception as e:
            logger.warning(f"Failed to clean up Parse entry: {str(e)}")

    async def _delete_live_db_object(self, obj_type: str, parse_id: str) -> None:
        """Delete an object from Parse server

        Args:
            obj_type: Type of the object
            parse_id: Parse object ID to delete
        """
        try:
            if self._parse is not None:
                await self._parse.delete(obj_type, parse_id)
                logger.debug(f"Deleted Parse object {parse_id} of type {obj_type}")
        except Exception as e:
            logger.warning(f"Failed to delete Parse object {parse_id}: {str(e)}")

    def cleanup_orphaned_parse_entries(self) -> int:
        """Clean up Parse registry entries that don't have corresponding objects

        Returns:
            int: Number of orphaned entries cleaned up
        """
        try:
            orphaned_count = 0
            orphaned_uris = []

            # Find all URIs in Parse registry
            for uri in list(self._parse_register.keys()):
                # Check if any object has this URI
                found = False
                for obj_type_dict in self.app._obj_container.values():
                    for obj in obj_type_dict.values():
                        if hasattr(obj, 'get_uri'):
                            try:
                                if obj.get_uri() == uri:
                                    found = True
                                    break
                            except Exception:
                                continue
                    if found:
                        break

                # If no object found with this URI, mark as orphaned
                if not found:
                    orphaned_uris.append(uri)

            # Remove orphaned entries
            for uri in orphaned_uris:
                del self._parse_register[uri]
                orphaned_count += 1
                logger.debug(f"Removed orphaned Parse registry entry: {uri}")

            if orphaned_count > 0:
                logger.info(f"Cleaned up {orphaned_count} orphaned Parse registry entries")

            return orphaned_count

        except Exception as e:
            logger.error(f"Failed to cleanup orphaned Parse entries: {str(e)}")
            return 0

    def get_parse_registry_stats(self) -> Dict[str, Any]:
        """Get statistics about the Parse registry

        Returns:
            Dict containing registry statistics
        """
        try:
            stats = {
                "total_entries": len(self._parse_register),
                "entries": dict(self._parse_register),
                "object_count_by_type": {}
            }

            # Count objects by type
            for obj_type, obj_dict in self.app._obj_container.items():
                stats["object_count_by_type"][obj_type] = len(obj_dict)

            return stats

        except Exception as e:
            logger.error(f"Failed to get Parse registry stats: {str(e)}")
            return {"error": str(e)}

    async def connect(self) -> StatusCode:
        """Establish WebSocket connection to Parse Server."""
        try:
            if not all([self.ws_url, self.app_id, self.js_key]):
                logger.error("Missing required Parse configuration")
                await self.update_state_indicator("connected", False)
                return StatusCode.FAILURE

            # Create headers dictionary
            headers = {
                "X-Parse-Application-Id": self.app_id,
                "X-Parse-JavaScript-Key": self.js_key,
                "X-Parse-Client-Key": self.js_key
            }

            # Connect to WebSocket
            logger.info(f"Connecting to WebSocket at: {self.ws_url}")

            self._ws = await asyncio.wait_for(
                websockets.connect(
                    self.ws_url,
                    additional_headers=headers,
                    subprotocols=["parse"]
                ),
                timeout=5.0
            )

            # Start message handling
            self._message_handler_task = asyncio.create_task(self.handle_messages())

            # Update state
            await self.update_state_indicator("connected", True)
            await self.update()
            logger.info("Connected to Parse Server")
            return StatusCode.SUCCESS

        except asyncio.TimeoutError:
            logger.error("Connection timed out")
            if self._ws:
                await self._ws.close()
                self._ws = None
            await self.update_state_indicator("connected", False)
            await self.update()
            return StatusCode.FAILURE
        except Exception as e:
            logger.error(f"Failed to connect to Parse Server: {str(e)}")
            if self._ws:
                await self._ws.close()
                self._ws = None
            await self.update_state_indicator("connected", False)
            await self.update()
            return StatusCode.FAILURE

    async def disconnect(self) -> StatusCode:
        """Close WebSocket connection."""
        try:
            # Cancel message handler
            if self._message_handler_task:
                self._message_handler_task.cancel()
                try:
                    await self._message_handler_task
                except asyncio.CancelledError:
                    pass
                self._message_handler_task = None

            # Close connection
            if self._ws:
                await self._ws.close()
                self._ws = None
                self._subscriptions.clear()

                # Update state
                await self.update_state_indicator("connected", False)
                await self.update_state_indicator("subscriptions", 0)
                await self.update()

                logger.info("Disconnected from Parse Server")
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to disconnect: {str(e)}")
            self._ws = None
            self._message_handler_task = None
            await self.update_state_indicator("connected", False)
            await self.update()
            return StatusCode.FAILURE

    async def subscribe(self, class_name: str, query: Dict[str, Any],
                       handlers: Dict[str, Callable]) -> StatusCode:
        """Subscribe to Parse LiveQuery events."""
        try:
            if not self._ws:
                return StatusCode.FAILURE

            # Create subscription request
            request = {
                "op": "subscribe",
                "requestId": len(self._subscriptions) + 1,
                "query": {
                    "className": class_name,
                    "where": query
                }
            }

            # Send subscription request
            await self._ws.send(json.dumps(request))

            # Store handlers
            subscription_id = request["requestId"]
            self._subscriptions[subscription_id] = {
                "class_name": class_name,
                "query": query,
                "handlers": handlers
            }

            # Update state
            await self.update_state_indicator("subscriptions", len(self._subscriptions))

            logger.info(f"Subscribed to {class_name}")
            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Subscription error: {str(e)}")
            return StatusCode.FAILURE

    async def unsubscribe(self, subscription_id: int) -> StatusCode:
        """Unsubscribe from Parse LiveQuery events."""
        try:
            if not self._ws or subscription_id not in self._subscriptions:
                return StatusCode.FAILURE

            request = {
                "op": "unsubscribe",
                "requestId": subscription_id
            }

            await self._ws.send(json.dumps(request))
            response = await self._ws.recv()
            response_data = json.loads(response)

            if response_data.get("op") == "unsubscribed":
                del self._subscriptions[subscription_id]

                # Update state
                await self.update_state_indicator("subscriptions", len(self._subscriptions))

                logger.info(f"Unsubscribed from subscription {subscription_id}")
                return StatusCode.SUCCESS
            else:
                logger.error(f"Unsubscribe failed: {response_data}")
                return StatusCode.FAILURE

        except Exception as e:
            logger.error(f"Unsubscribe error: {str(e)}")
            return StatusCode.FAILURE

    async def handle_messages(self):
        """Handle incoming WebSocket messages."""
        try:
            while self._ws:
                try:
                    message = await asyncio.wait_for(self._ws.recv(), timeout=1.0)
                    data = json.loads(message)

                    op = data.get("op")
                    if op == "create":
                        await self._handle_create(data)
                    elif op == "update":
                        await self._handle_update(data)
                    elif op == "delete":
                        await self._handle_delete(data)
                    elif op == "enter":
                        await self._handle_enter(data)
                    elif op == "leave":
                        await self._handle_leave(data)
                    elif op == "error":
                        logger.error(f"WebSocket error: {data.get('error')}")

                except asyncio.TimeoutError:
                    continue
                except websockets.exceptions.ConnectionClosed:
                    logger.info("WebSocket connection closed")
                    break
                except asyncio.CancelledError:
                    logger.info("Message handler cancelled")
                    break
                except Exception as e:
                    logger.error(f"Error handling message: {str(e)}")

        except Exception as e:
            logger.error(f"Error in message handler: {str(e)}")
        finally:
            self._message_handler_task = None
            await self.update_state_indicator("connected", False)

    async def _handle_create(self, data: Dict[str, Any]):
        """Handle create event."""
        subscription_id = data.get("requestId")
        if subscription_id in self._subscriptions:
            handler = self._subscriptions[subscription_id]["handlers"].get("create")
            if handler:
                await handler(data.get("object"))

    async def _handle_update(self, data: Dict[str, Any]):
        """Handle update event."""
        subscription_id = data.get("requestId")
        if subscription_id in self._subscriptions:
            handler = self._subscriptions[subscription_id]["handlers"].get("update")
            if handler:
                await handler(data.get("object"))

    async def _handle_delete(self, data: Dict[str, Any]):
        """Handle delete event."""
        subscription_id = data.get("requestId")
        if subscription_id in self._subscriptions:
            handler = self._subscriptions[subscription_id]["handlers"].get("delete")
            if handler:
                await handler(data.get("object"))

    async def _handle_enter(self, data: Dict[str, Any]):
        """Handle enter event."""
        subscription_id = data.get("requestId")
        if subscription_id in self._subscriptions:
            handler = self._subscriptions[subscription_id]["handlers"].get("enter")
            if handler:
                await handler(data.get("object"))

    async def _handle_leave(self, data: Dict[str, Any]):
        """Handle leave event."""
        subscription_id = data.get("requestId")
        if subscription_id in self._subscriptions:
            handler = self._subscriptions[subscription_id]["handlers"].get("leave")
            if handler:
                await handler(data.get("object"))

    def _get_headers(self, use_master_key: bool = False) -> Dict[str, str]:
        """Get headers for Parse Server requests."""
        headers = {
            "X-Parse-Application-Id": self.app_id,
            "Content-Type": "application/json"
        }

        if use_master_key and self.master_key:
            headers["X-Parse-Master-Key"] = self.master_key
        else:
            headers["X-Parse-JavaScript-Key"] = self.js_key

        return headers

    async def ensure_class_exists(self, class_name: str, schema: Optional[Dict[str, Any]] = None) -> bool:
        """Ensure a Parse class exists, create it if it doesn't."""
        try:
            if class_name in self._schema_cache:
                return True

            headers = self._get_headers(use_master_key=True)

            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.http_url}/schemas/{class_name}",
                    headers=headers
                ) as response:
                    if response.status == 200:
                        schema_data = await response.json()
                        self._schema_cache[class_name] = schema_data
                        await self.update_state_indicator("schemas", len(self._schema_cache))
                        return True
                    elif response.status == 404:
                        if schema is None:
                            schema = {
                                "className": class_name,
                                "fields": {
                                    "createdAt": {"type": "Date"},
                                    "updatedAt": {"type": "Date"},
                                    "ACL": {"type": "ACL"}
                                }
                            }

                        async with session.post(
                            f"{self.http_url}/schemas/{class_name}",
                            headers=headers,
                            json=schema
                        ) as create_response:
                            if create_response.status in (200, 201):
                                self._schema_cache[class_name] = await create_response.json()
                                await self.update_state_indicator("schemas", len(self._schema_cache))
                                return True

            return False

        except Exception as e:
            logger.error(f"Error ensuring class exists: {str(e)}")
            return False

    async def query(self, class_name: str, query: Dict[str, Any]) -> Dict[str, Any]:
        """Execute Parse query."""
        try:
            headers = self._get_headers(use_master_key=False)

            params = {}
            if "where" in query:
                params["where"] = json.dumps(query["where"])
            if "limit" in query:
                params["limit"] = query["limit"]
            if "skip" in query:
                params["skip"] = query["skip"]
            if "order" in query:
                params["order"] = query["order"]

            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.http_url}/classes/{class_name}",
                    headers=headers,
                    params=params
                ) as response:
                    if response.status == 200:
                        return await response.json()
                    else:
                        logger.error(f"Query failed: {response.status}")
                        return None

        except Exception as e:
            logger.error(f"Query error: {str(e)}")
            return None

    async def create(self, class_name: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """Create Parse object."""
        try:
            if not await self.ensure_class_exists(class_name):
                logger.error(f"Cannot create object: class {class_name} does not exist")
                return None

            headers = self._get_headers(use_master_key=False)

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.http_url}/classes/{class_name}",
                    headers=headers,
                    json=data
                ) as response:
                    if response.status == 201:
                        return await response.json()
                    else:
                        logger.error(f"Create failed: {response.status}")
                        return None

        except Exception as e:
            logger.error(f"Create error: {str(e)}")
            return None

    async def update_object(self, class_name: str, object_id: str,
                    data: Dict[str, Any]) -> Dict[str, Any]:
        """Update Parse object.

        Args:
            class_name: Parse class name
            object_id: Object ID
            data: Update data

        Returns:
            Updated object
        """
        try:
            headers = self._get_headers(use_master_key=False)

            async with aiohttp.ClientSession() as session:
                async with session.put(
                    f"{self.http_url}/classes/{class_name}/{object_id}",
                    headers=headers,
                    json=data
                ) as response:
                    if response.status == 200:
                        return await response.json()
                    else:
                        logger.error(f"Update failed: {response.status}")
                        return None

        except Exception as e:
            logger.error(f"Update error: {str(e)}")
            return None

    async def delete(self, class_name: str, object_id: str) -> bool:
        """Delete Parse object."""
        try:
            headers = self._get_headers(use_master_key=False)

            async with aiohttp.ClientSession() as session:
                async with session.delete(
                    f"{self.http_url}/classes/{class_name}/{object_id}",
                    headers=headers
                ) as response:
                    if response.status == 200:
                        return True
                    else:
                        logger.error(f"Delete failed: {response.status}")
                        return False

        except Exception as e:
            logger.error(f"Delete error: {str(e)}")
            return False

    async def register_interface(self, interface_id: str, interface: Any) -> int:
        """Register a Parse interface with this gateway.

        Args:
            interface_id: Unique identifier for the interface
            interface: Interface object to register

        Returns:
            StatusCode indicating success/failure
        """
        try:
            return await self.create_interface(interface_id, interface)
        except Exception as e:
            logger.error(f"Failed to register Parse interface: {str(e)}")
            return StatusCode.FAILURE

    async def unregister_interface(self, interface_id: str) -> int:
        """Unregister a Parse interface from this gateway.

        Args:
            interface_id: Interface identifier to unregister

        Returns:
            StatusCode indicating success/failure
        """
        try:
            return await self.remove_interface(interface_id)
        except Exception as e:
            logger.error(f"Failed to unregister Parse interface: {str(e)}")
            return StatusCode.FAILURE

    def is_connected(self) -> bool:
        """Check if Parse Server is connected."""
        return self._ws is not None

    async def get_interface_stats(self) -> Dict[str, Any]:
        """Get statistics about registered interfaces.

        Returns:
            Dict containing interface statistics
        """
        try:
            stats = {
                "total_interfaces": len(self._interfaces),
                "interface_ids": list(self._interfaces.keys()),
                "connection_status": self.is_connected(),
                "subscriptions": len(self._subscriptions),
                "cached_schemas": len(self._schema_cache)
            }
            return stats
        except Exception as e:
            logger.error(f"Failed to get interface stats: {str(e)}")
            return {"error": str(e)}
