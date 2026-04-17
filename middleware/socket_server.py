import socket, logging, json, asyncio, ipaddress
from typing import Dict, Any, Optional, List, Union
from threading import Thread
from middleware.basic_middleware import BasicMiddleware
from interfaces.socket_interface import SocketInterface, JSONSocketInterface, TextSocketInterface
from utils.features.data_conversion import convert, is_json, is_partial_json
from utils.features.status_codes import StatusCode 
from utils.socket_communication import send, receive_message, get_ip_address
from utils.features.logger import setup_logger

logger = setup_logger(__name__)

class SocketServer(BasicMiddleware, Thread):
    """
    Socket server middleware for managing a single socket daemon.
    Accepts all client connections and delegates message handling to registered SocketInterface handlers.
    """
    
    def __init__(self, _id: Optional[str] = None, description: str = "Socket Server Middleware", app: Optional[Any] = None, 
                 host: str = "0.0.0.0", port: int = 5555, allowed_ips: Optional[List[str]] = None, allowed_networks: Optional[List[str]] = None):
        """
        Initialize the socket server middleware.
        
        Args:
            _id: Optional identifier
            description: Server description
            app: Reference to the main application
            host: Host IP address for the socket server
            port: Port for the socket server
        """
        BasicMiddleware.__init__(self, _id=_id, description=description, app=app)
        Thread.__init__(self)
        self.host = host
        self.port = port
        self._event_loop: Optional[asyncio.AbstractEventLoop] = None
        self._running = False
        self._server: Optional[asyncio.AbstractServer] = None
        self._clients: Dict[str, Any] = {}
        
        # Initialize IP filtering attributes
        # Convert string IPs to ip_address objects
        self._allowed_ips: List[ipaddress.ip_address] = [ipaddress.ip_address(ip) for ip in (allowed_ips or [])]
        # Convert string networks to ip_network objects 
        self._allowed_networks: List[ipaddress.ip_network] = [ipaddress.ip_network(net) for net in (allowed_networks or [])]
        
        # Initialize TCP/IP device registry for legacy support
        self._tcp_ip_devices: Dict[str, Any] = {}
        
        # Note: Using inherited self._interfaces from BasicMiddleware

    async def register_interface(self, interface):
        """
        Register a SocketInterface handler for message processing.
        Uses inherited create_interface method from BasicMiddleware.
        """
        try:
            interface_id = interface.id
            result = await self.create_interface(interface_id, interface)
            if result == StatusCode.SUCCESS:
                logger.info(f"Registered interface {interface_id} for message handling")
            return result
        except Exception as e:
            logger.error(f"Failed to register interface: {str(e)}")
            return StatusCode.FAILURE

    def start(self) -> int:
        """
        Start the socket server daemon (single socket, single event loop).
        """
        try:
            if self._running:
                logger.warning("SocketServer is already running")
                return StatusCode.FAILURE
                
            self._running = True
            super().start()  # Start the thread
            
            # Wait for event loop to be ready
            import time
            max_wait = 50  # 5 seconds max
            wait_count = 0
            while wait_count < max_wait and self._event_loop is None:
                time.sleep(0.1)
                wait_count += 1
            
            if self._event_loop is None:
                logger.error("SocketServer event loop failed to start")
                self._running = False
                return StatusCode.FAILURE
            
            logger.info(f"SocketServer started on {self.host}:{self.port}")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to start SocketServer: {str(e)}")
            self._running = False
            return StatusCode.FAILURE

    def stop(self) -> int:
        """
        Stop the socket server daemon and close all connections.
        """
        try:
            if not self._running:
                return StatusCode.SUCCESS
                
            self._running = False
            
            # Close all client connections
            if self._event_loop is not None:
                for client_id in list(self._clients.keys()):
                    try:
                        future = asyncio.run_coroutine_threadsafe(
                            self._disconnect_client(client_id), 
                            self._event_loop
                        )
                        future.result(timeout=2.0)
                    except Exception as e:
                        logger.error(f"Error disconnecting client {client_id}: {str(e)}")
            
            # Stop the server
            if self._event_loop is not None:
                logger.info("Stopping server loop")
                self._event_loop.call_soon_threadsafe(self._event_loop.stop)
            
            self.join(timeout=5.0)
            logger.info("SocketServer stopped")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to stop SocketServer: {str(e)}")
            return StatusCode.FAILURE

    def run(self):
        """
        Run the server in a separate thread.
        """
        try:
            self._event_loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._event_loop)
            
            # Keep the binding IP and endpoint IP separate
            binding_ip = self.host # Use for socket binding (should be "0.0.0.0" for all interfaces)
            endpoint_ip = "127.0.0.1"  # Use for app endpoint and URI generation
                
            if self.app is not None:
                # Resolve IP for endpoint/URI generation, but keep binding to 0.0.0.0
                if binding_ip == "0.0.0.0" and self.app.dns_server is not None:
                    endpoint_ip = get_ip_address(dns_server=self.app.dns_server)
                    
                self.app.endpoint = f"{endpoint_ip}:{self.port}"
                self.app.uri = f"{self.app.id}@{self.app.endpoint}"
                self.app.ip = endpoint_ip
                self.app.port = self.port
                
                self.uri = f"{self.id}@{self.app.endpoint}"
            
            logger.info("SocketServer thread started")
            
            # Start the server
            self._event_loop.run_until_complete(self._start_server())
            
            # Run the event loop
            self._event_loop.run_forever()
            logger.info("SocketServer loop stopped")
            
        except Exception as e:
            logger.error(f"SocketServer error: {str(e)}")
        finally:
            if self._server:
                self._server.close()
            self._event_loop.close()
            self._running = False
            logger.info("SocketServer thread closed")

    async def _start_server(self):
        """Start the asyncio server."""
        try:
            self._server = await asyncio.start_server(
                self.handle_client,
                self.host,
                self.port
            )
            logger.info(f"Server listening on {self.host}:{self.port}")
            
        except Exception as e:
            logger.error(f"Failed to start server: {str(e)}")
            self._running = False
            raise

    async def handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        """
        Handle a new client connection. Read messages and delegate to the appropriate SocketInterface.
        """
        client_addr = writer.get_extra_info('peername')
        client_id = f"{client_addr[0]}:{client_addr[1]}"
        
        try:
            logger.debug(f"New client connected: {client_id}")
            
            # Store client connection
            self._clients[client_id] = {
                'reader': reader,
                'writer': writer,
                'addr': client_addr,
                'connected_at': asyncio.get_event_loop().time()
            }
            
            # Handle messages based on interface capabilities
            # Use enhanced can_handle() as documented in interfaces/README.md
            while True:
                try:
                    # Read initial data from client
                    data = await asyncio.wait_for(reader.read(4096), timeout=30.0)
                    if not data:
                        # Client disconnected or no more data
                        logger.debug(f"No more data from {client_id}, client disconnected")
                        break
                    
                    message = data.decode('utf-8', errors='ignore').strip()
                    if not message:
                        # Empty message, continue reading
                        continue
                    
                    logger.debug(f"Received initial data from {client_id}: {message[:100]}...")
                    
                    # Try JSON interfaces first
                    json_handled = False
                    for interface in self._interfaces.values():
                        if getattr(interface, 'message_format', '') == 'json':
                            if interface.can_handle(message):
                                logger.debug(f"JSON interface {interface.id} can handle message")
                                json_handled = True  # Mark as handled regardless of success/failure
                                
                                # If partial JSON, keep reading until complete
                                while is_partial_json(message) and not is_json(message):
                                    try:
                                        more_data = await asyncio.wait_for(reader.read(1024), timeout=0.5)
                                        logger.debug(f"More data: {more_data}")
                                        if not more_data:
                                            logger.debug("No more data while reading partial JSON")
                                            break
                                        message += more_data.decode('utf-8', errors='ignore')
                                        logger.debug(f"Accumulated message: {message[:100]}...")
                                    except asyncio.TimeoutError:
                                        logger.debug("Timeout while reading partial JSON - treating as incomplete")
                                        break
                                
                                # Process complete JSON message
                                if is_json(message):
                                    status_code, result = await interface.handle(client_id, message)
                                    if status_code == StatusCode.SUCCESS:
                                        logger.debug(f"JSON interface {interface.id} successfully processed message")
                                        
                                        # Send the actual result back to client
                                        if result is not None:
                                            if isinstance(result, (dict, list)):
                                                response = json.dumps(result)
                                            else:
                                                response = str(result)
                                        else:
                                            response = str(StatusCode.SUCCESS)
                                        
                                        await self._send_to_client(client_id, response)
                                        break
                                    else:
                                        # Send failure response
                                        await self._send_to_client(client_id, str("error: failed to complete JSON message"))
                                        break
                                else:
                                    logger.warning(f"Failed to complete JSON message from {client_id}")
                                    await self._send_to_client(client_id, str("error: failed to complete JSON message"))
                                    break
                    
                    if json_handled:
                        # JSON message was successfully processed, continue to next message
                        continue
                    
                    # If no JSON interface handled it, try text interfaces
                    text_handled = False
                    for interface in self._interfaces.values():
                        if getattr(interface, 'message_format', '') == 'text':
                            if interface.can_handle(message):
                                status_code, result = await interface.handle(client_id, message)
                                if status_code == StatusCode.SUCCESS:
                                    text_handled = True
                                    logger.debug(f"Text interface {interface.id} handled message")
                                    
                                    # Send response back to client for text messages
                                    if result is not None:
                                        response = str(result)
                                    else:
                                        response = "OK"  # Simple acknowledgment for text messages
                                    
                                    await self._send_to_client(client_id, response)
                                    break
                                else:
                                    # Send failure response for text
                                    await self._send_to_client(client_id, "ERROR")
                                    break
                    
                    if not text_handled:
                        logger.warning(f"No interface found to handle message from {client_id}: {message[:100]}...")
                        # Send error response and continue (don't break, client might send other messages)
                        await self._send_to_client(client_id, "ERROR: No handler found for message format")
                        
                except UnicodeDecodeError as e:
                    logger.error(f"Unicode decode error from {client_id}: {str(e)}")
                    await self._send_to_client(client_id, "ERROR: Invalid message encoding")
                    continue
                except asyncio.TimeoutError:
                    logger.debug(f"Client {client_id} timeout")
                    break
                except Exception as e:
                    logger.error(f"Error processing message from {client_id}: {str(e)}")
                    break
                    
        except Exception as e:
            logger.error(f"Error handling client {client_id}: {str(e)}")
        finally:
            await self._disconnect_client(client_id)

    async def _disconnect_client(self, client_id: str):
        """Disconnect a client and clean up resources."""
        try:
            if client_id in self._clients:
                client = self._clients[client_id]
                writer = client['writer']
                
                # Check if writer is already closed
                if not writer.is_closing():
                    try:
                        writer.close()
                    except Exception as close_error:
                        logger.debug(f"Error closing writer for {client_id}: {str(close_error)}")
                
                # Wait for writer to close, but handle exceptions gracefully
                try:
                    await writer.wait_closed()
                except Exception as wait_error:
                    logger.debug(f"Error waiting for writer closure for {client_id}: {str(wait_error)}")
                
                # Remove client from dictionary
                del self._clients[client_id]
                logger.info(f"Client {client_id} disconnected")
            else:
                logger.debug(f"Client {client_id} not found in client list during disconnect")
            
        except Exception as e:
            logger.error(f"Error disconnecting client {client_id}: {type(e).__name__}: {str(e)}")
            # Ensure client is removed from dictionary even if disconnect fails
            try:
                if client_id in self._clients:
                    del self._clients[client_id]
            except Exception as cleanup_error:
                logger.error(f"Failed to remove client {client_id} from client list: {str(cleanup_error)}")

    async def _send_to_client(self, client_id: str, message: str) -> int:
        """Send a message to a specific client."""
        try:
            if client_id not in self._clients:
                logger.warning(f"Client {client_id} not found")
                return StatusCode.FAILURE
            
            client = self._clients[client_id]
            writer = client['writer']
            
            writer.write(message.encode())
            await writer.drain()
            
            logger.debug(f"Sent message to {client_id}: {message}")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to send message to {client_id}: {str(e)}")
            return StatusCode.FAILURE

    def get_status(self) -> Dict[str, Any]:
        """
        Get the status of the socket server and registered interfaces.
        Uses inherited _interfaces from BasicMiddleware.
        """
        try:
            interface_status = []
            for interface_id, interface in self._interfaces.items():
                interface_status.append({
                    'id': interface_id,
                    'description': getattr(interface, 'description', 'Unknown'),
                    'type': getattr(interface, 'message_format', 'unknown')
                })
            
            return {
                'server_id': self.id,
                'running': self._running,
                'host': self.host,
                'port': self.port,
                'connected_clients': len(self._clients),
                'client_list': list(self._clients.keys()),
                'registered_interfaces': len(self._interfaces),
                'interfaces': interface_status
            }
            
        except Exception as e:
            logger.error(f"Error getting status: {str(e)}")
            return {
                'server_id': self.id,
                'running': self._running,
                'error': str(e)
            }

    async def is_ip_allowed(self, ip: str) -> bool:
        """
        Check if an IP address is allowed to connect.
        
        Args:
            ip: IP address to check
            
        Returns:
            bool: True if IP is allowed, False otherwise
        """
        try:
            logger.debug(f"Checking if IP {ip} is allowed")
            
            # If no restrictions are set, allow all IPs
            if not self._allowed_ips and not self._allowed_networks:
                return True
                
            try:
                client_ip = ipaddress.ip_address(ip)
                
                # Check specific IPs
                if client_ip in self._allowed_ips:
                    logger.debug(f"IP {ip} allowed (specific IP match)")
                    return True
                    
                # Check IP ranges
                for network in self._allowed_networks:
                    if client_ip in network:
                        logger.debug(f"IP {ip} allowed (network match: {network})")
                        return True
                        
                logger.debug(f"IP {ip} not allowed")
                return False
                
            except ValueError as e:
                logger.error(f"Invalid IP address {ip}: {str(e)}")
                return False
                
        except Exception as e:
            logger.error(f"Error checking IP allowance for {ip}: {str(e)}")
            return False

    async def create_socket_interface(self, interface_name: str, message_format: str = "json") -> str:
        """
        Create a new socket interface.
        Uses inherited create_interface method from BasicMiddleware.
        
        Args:
            interface_name: Name for the socket interface
            message_format: Format of incoming messages ('json' or 'text')
            
        Returns:
            str: Interface ID if successful, None if failed
        """
        try:
            logger.debug(f"Creating socket interface: {interface_name} (format: {message_format})")
            
            # Create the appropriate socket interface based on message format
            if message_format.lower() == "json":
                socket_interface = JSONSocketInterface(
                    _id=f"{interface_name}",
                    description=f"JSON Socket interface for {interface_name}",
                    app=self.app,
                    interface_name=interface_name
                )
            elif message_format.lower() == "text":
                socket_interface = TextSocketInterface(
                    _id=f"{interface_name}",
                    description=f"Text Socket interface for {interface_name}",
                    app=self.app,
                    interface_name=interface_name
                )
            else:
                logger.error(f"Unsupported message format: {message_format}. Supported formats: 'json', 'text'")
                return None
            
            # Initialize the socket interface (this starts the listening)
            init_result = await socket_interface.run_init()
            if init_result != StatusCode.SUCCESS:
                logger.error(f"Failed to initialize socket interface {interface_name}")
                return None
            
            # Use inherited interface management from BasicMiddleware
            interface_id = await socket_interface.get("id")
            result = await self.create_interface(interface_id, socket_interface)
            
            if result == StatusCode.SUCCESS:
                logger.info(f"Created socket interface: {interface_id} (format: {message_format})")
                return interface_id
            else:
                logger.error(f"Failed to register socket interface {interface_name}")
                return None
            
        except Exception as e:
            logger.error(f"Failed to create socket interface {interface_name}: {str(e)}")
            return None

    async def remove_socket_interface(self, interface_id: str) -> int:
        """
        Remove a socket interface.
        Uses inherited remove_interface method from BasicMiddleware.
        
        Args:
            interface_id: ID of the interface to remove
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            logger.debug(f"Removing socket interface: {interface_id}")
            
            # Use inherited interface management from BasicMiddleware
            if interface_id in self._interfaces:
                socket_interface = self._interfaces[interface_id]
                
                # Ensure it's a SocketInterface
                if isinstance(socket_interface, SocketInterface):
                    # Use inherited remove_interface method first
                    result = await self.remove_interface(interface_id)
                    
                    # Clean up the interface
                    await socket_interface.destroy()
                    
                    if result == StatusCode.SUCCESS:
                        logger.info(f"Removed socket interface: {interface_id}")
                        return StatusCode.SUCCESS
                    else:
                        logger.error(f"Failed to remove interface {interface_id} from middleware")
                        return StatusCode.FAILURE
                else:
                    logger.error(f"Interface {interface_id} is not a SocketInterface")
                    return StatusCode.FAILURE
            else:
                logger.warning(f"Socket interface {interface_id} not found")
                return StatusCode.FAILURE
                
        except Exception as e:
            logger.error(f"Failed to remove socket interface {interface_id}: {str(e)}")
            return StatusCode.FAILURE

    async def get_socket_interface(self, interface_id: str) -> Optional[SocketInterface]:
        """Get a socket interface by ID using inherited interface management."""
        try:
            logger.debug(f"Getting socket interface: {interface_id}")
            
            interface = self._interfaces.get(interface_id)
            if isinstance(interface, SocketInterface):
                return interface
            return None
            
        except Exception as e:
            logger.error(f"Error getting socket interface {interface_id}: {str(e)}")
            return None

    async def list_socket_interfaces(self) -> Dict[str, Dict[str, Any]]:
        """List all socket interfaces and their status using inherited interface management."""
        try:
            logger.debug("Listing all socket interfaces")
            
            result = {}
            for interface_id, interface in self._interfaces.items():
                if isinstance(interface, SocketInterface):
                    result[interface_id] = await interface.get_status()
            return result
            
        except Exception as e:
            logger.error(f"Error listing socket interfaces: {str(e)}")
            return {}

    async def _get_next_available_port(self) -> int:
        """Get the next available port in the range."""
        try:
            for port in range(self.port, self.port + 1):
                if await self._is_port_available(port):
                    return port
            
            raise Exception("No available ports in the specified range")
            
        except Exception as e:
            logger.error(f"Error finding available port: {str(e)}")
            raise

    async def _is_port_available(self, port: int) -> bool:
        """Check if a port is available."""
        try:
            # Use asyncio executor for socket operations
            loop = asyncio.get_event_loop()
            
            def check_port():
                try:
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                        s.bind((self.host, port))
                        return True
                except OSError:
                    return False
            
            return await loop.run_in_executor(None, check_port)
            
        except Exception as e:
            logger.error(f"Error checking port availability for {port}: {str(e)}")
            return False

    async def handle_notification(self, subject: str, obj_data: Optional[Dict[str, Any]] = None) -> int:
        """
        Handle notifications from socket interfaces and other sources.
        Extends inherited handle_notification from BasicMiddleware.
        """
        try:
            logger.debug(f"Handling notification: {subject}")
            
            # Handle parent notifications first
            parent_result = await super().handle_notification(subject, obj_data)
            
            # Handle socket-specific notifications
            if subject == "client_connected":
                await self._handle_client_connected(obj_data)
            elif subject == "client_disconnected":
                await self._handle_client_disconnected(obj_data)
            elif subject == "client_message":
                await self._handle_client_message(obj_data)
            elif subject == "process_scenario_request":
                return await self._process_scenario_request(obj_data)
            elif subject == "process_device_request":
                return await self._process_device_request(obj_data)
            
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Error handling notification: {str(e)}")
            return StatusCode.FAILURE

    async def _handle_client_connected(self, obj_data: Dict[str, Any]):
        """Handle client connection notification."""
        try:
            interface_id = obj_data.get('interface_id')
            client_id = obj_data.get('client_id')
            client_addr = obj_data.get('client_addr')
            
            logger.info(f"Client {client_id} connected to interface {interface_id}")
            
            # Check IP filtering
            if not await self.is_ip_allowed(client_addr[0]):
                logger.warning(f"Connection rejected from unauthorized IP: {client_addr[0]}")
                socket_interface = await self.get_socket_interface(interface_id)
                if socket_interface:
                    await socket_interface.disconnect_client(client_id)
                    
        except Exception as e:
            logger.error(f"Error handling client connected: {str(e)}")

    async def _handle_client_disconnected(self, obj_data: Dict[str, Any]):
        """Handle client disconnection notification."""
        try:
            interface_id = obj_data.get('interface_id')
            client_id = obj_data.get('client_id')
            
            logger.info(f"Client {client_id} disconnected from interface {interface_id}")
            
        except Exception as e:
            logger.error(f"Error handling client disconnected: {str(e)}")

    async def _handle_client_message(self, obj_data: Dict[str, Any]):
        """Handle client message notification."""
        try:
            interface_id = obj_data.get('interface_id')
            client_id = obj_data.get('client_id')
            message = obj_data.get('message')
            
            logger.debug(f"Message from {client_id} on interface {interface_id}: {message}")
            
            # Process the message (this is where you'd add your business logic)
            await self._process_client_message(interface_id, client_id, message)
            
        except Exception as e:
            logger.error(f"Error handling client message: {str(e)}")

    async def _process_client_message(self, interface_id: str, client_id: str, message: Dict[str, Any]):
        """Process a client message (override this for custom logic)."""
        try:
            # Default processing - echo the message back
            socket_interface = await self.get_socket_interface(interface_id)
            if socket_interface:
                response = {"echo": message, "timestamp": asyncio.get_event_loop().time()}
                await socket_interface.send_to_client(client_id, json.dumps(response))
                
        except Exception as e:
            logger.error(f"Error processing message: {str(e)}")

    # Legacy methods for backward compatibility
    async def serve_tcp_ip_device(self, device: Any) -> int:
        """Legacy method for TCP/IP device support."""
        try:
            logger.debug(f"Serving TCP/IP device: {device}")
            
            # Use asyncio executor for potentially blocking device operations
            loop = asyncio.get_event_loop()
            
            def serve_device():
                cmd_result = device.send_cmd("ready")
                self._tcp_ip_devices[device.dev_data.get("ip")] = device
                return StatusCode.SUCCESS
            
            return await loop.run_in_executor(None, serve_device)
            
        except Exception as e:
            logger.error(f"Error serving TCP/IP device: {str(e)}")
            return StatusCode.FAILURE

    async def get_endpoint(self) -> str:
        """Get the primary endpoint (first socket interface)."""
        try:
            logger.debug("Getting primary endpoint")
            
            socket_interfaces = [iface for iface in self._interfaces.values() if isinstance(iface, SocketInterface)]
            if socket_interfaces:
                first_interface = socket_interfaces[0]
                return await first_interface.get_endpoint()
            return f"{self.host}:{self.port}"
            
        except Exception as e:
            logger.error(f"Error getting endpoint: {str(e)}")
            return f"{self.host}:{self.port}"

    async def get_local_port(self) -> int:
        """Get the port of the first socket interface."""
        try:
            logger.debug("Getting local port")
            
            socket_interfaces = [iface for iface in self._interfaces.values() if isinstance(iface, SocketInterface)]
            if socket_interfaces:
                first_interface = socket_interfaces[0]
                return first_interface.local_port
            return self.port
            
        except Exception as e:
            logger.error(f"Error getting local port: {str(e)}")
            return self.port
        
    async def get_local_ip(self) -> str:
        """Get the IP of the first socket interface."""
        try:
            logger.debug("Getting local IP")
            
            socket_interfaces = [iface for iface in self._interfaces.values() if isinstance(iface, SocketInterface)]
            if socket_interfaces:
                first_interface = socket_interfaces[0]
                return first_interface.local_ip
            return self.host
            
        except Exception as e:
            logger.error(f"Error getting local IP: {str(e)}")
            return self.host

    async def _process_scenario_request(self, obj_data: Dict[str, Any]) -> int:
        """
        Process scenario object requests (JSON format).
        Similar to scenario_socket.py's _process_scenario_request method.
        """
        try:
            interface_id = obj_data.get('interface_id')
            client_id = obj_data.get('client_id')
            client_addr = obj_data.get('client_addr')
            message_data = obj_data.get('message_data')
            writer = obj_data.get('writer')
            
            logger.debug(f"Processing scenario request from {client_id} on interface {interface_id}")
            
            # Check if client IP is allowed
            if not await self.is_ip_allowed(client_addr[0]):
                logger.warning(f"Connection rejected from unauthorized IP: {client_addr[0]}")
                await self._send_failure_response(writer)
                return StatusCode.FAILURE
            
            # Extract request parameters
            object_id = message_data.get("id")
            object_type = message_data.get("type") 
            function_name = message_data.get("function_name")
            args = message_data.get("args", [])
            kwargs = message_data.get("kwargs", {})
            
            if not all([object_id, function_name]):
                logger.error("Missing required parameters in scenario request")
                await self._send_failure_response(writer)
                return StatusCode.FAILURE
            
            # Get the scenario object from app
            try:
                sc_obj = await self.app.get_object(_id=object_id, obj_type=object_type)
                if sc_obj is None:
                    logger.error(f"Object {object_id} of type {object_type} not found")
                    await self._send_failure_response(writer)
                    return StatusCode.FAILURE
                
                # Check if it's a one-way call
                if kwargs.get("oneway"):
                    return await self._handle_oneway_call(writer, sc_obj, function_name, args, kwargs)
                
                # Handle regular call
                return await self._handle_regular_call(writer, sc_obj, function_name, args, kwargs)
                
            except AttributeError as e:
                logger.error(f"Function {function_name} not found on object {object_id}: {str(e)}")
                await self._send_failure_response(writer)
                return StatusCode.FAILURE
                
        except Exception as e:
            logger.error(f"Error processing scenario request: {str(e)}")
            if 'writer' in obj_data and obj_data['writer']:
                await self._send_failure_response(obj_data['writer'])
            return StatusCode.FAILURE

    async def _process_device_request(self, obj_data: Dict[str, Any]) -> int:
        """
        Process device requests (text format).
        Similar to scenario_socket.py's _handle_device_request method.
        """
        try:
            interface_id = obj_data.get('interface_id')
            client_id = obj_data.get('client_id')
            client_addr = obj_data.get('client_addr')
            message = obj_data.get('message')
            
            logger.debug(f"Processing device request from {client_id} on interface {interface_id}: {message}")
            
            # Check if client IP is allowed
            if not await self.is_ip_allowed(client_addr[0]):
                logger.warning(f"Connection rejected from unauthorized IP: {client_addr[0]}")
                return StatusCode.FAILURE
            
            # Check if this is a registered TCP/IP device
            client_ip = client_addr[0]
            if client_ip in self._tcp_ip_devices:
                device = self._tcp_ip_devices[client_ip]
                # Create async task for device action
                asyncio.create_task(device.in_action(message))
                logger.info(f"Forwarded device message to registered device {client_ip}")
                return StatusCode.SUCCESS
            else:
                # Try to find a middleware to handle this device request
                return await self._route_device_message(client_addr, message)
                
        except Exception as e:
            logger.error(f"Error processing device request: {str(e)}")
            return StatusCode.FAILURE

    async def _route_device_message(self, client_addr: tuple, message: str) -> int:
        """Route device message to appropriate middleware or handler."""
        try:
            # This is where you can implement custom device routing logic
            # For now, we'll just log and return success
            logger.info(f"Received device message from {client_addr[0]}: {message}")
            
            # You can extend this to:
            # 1. Route to specific middleware based on message content
            # 2. Parse message format and determine handler
            # 3. Store message for later processing
            # 4. Forward to other services
            
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Error routing device message: {str(e)}")
            return StatusCode.FAILURE

    async def _handle_oneway_call(self, writer: asyncio.StreamWriter, sc_obj: Any,
                                 function_name: str, args: list, kwargs: dict) -> int:
        """Handle one-way asynchronous calls."""
        try:
            # Remove oneway flag
            del kwargs["oneway"]
            
            # Send immediate success response
            writer.write(str(StatusCode.SUCCESS).encode())
            await writer.drain()
            writer.close()
            await writer.wait_closed()
            
            # Execute function asynchronously
            func = getattr(sc_obj, function_name)
            if asyncio.iscoroutinefunction(func):
                asyncio.create_task(func(*args, **kwargs))
            else:
                # Run in executor for blocking functions
                loop = asyncio.get_event_loop()
                asyncio.create_task(loop.run_in_executor(None, lambda: func(*args, **kwargs)))
            
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Error in oneway call: {str(e)}")
            return StatusCode.FAILURE

    async def _handle_regular_call(self, writer: asyncio.StreamWriter, sc_obj: Any,
                                 function_name: str, args: list, kwargs: dict) -> int:
        """Handle regular synchronous/asynchronous calls."""
        try:
            logger.debug(f"Handling regular call: {function_name}")
            func = getattr(sc_obj, function_name)

            # Execute function
            if asyncio.iscoroutinefunction(func):
                result = await func(*args, **kwargs)
            else:
                # For blocking functions, consider using executor
                result = func(*args, **kwargs)

            # Send response
            if isinstance(result, dict):
                result = json.dumps(result)
            
            writer.write(str(result).encode())
            await writer.drain()
            writer.close()
            await writer.wait_closed()
            
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Error in regular call: {str(e)}")
            await self._send_failure_response(writer)
            return StatusCode.FAILURE

    async def _send_failure_response(self, writer: asyncio.StreamWriter) -> int:
        """Send failure response and close connection."""
        try:
            writer.write(str(StatusCode.FAILURE).encode())
            await writer.drain()
            writer.close()
            await writer.wait_closed()
            return StatusCode.FAILURE
        except Exception as e:
            logger.error(f"Error sending failure response: {str(e)}")
            return StatusCode.FAILURE