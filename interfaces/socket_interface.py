from interfaces.basic_interface import BasicInterface
from typing import Any, Dict, Tuple
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from utils.features.data_conversion import is_json, is_partial_json
import json
import asyncio
import socket
import logging

logger = setup_logger(__name__)

class SocketInterface(BasicInterface):
    """
    SocketInterface for handling/parsing messages of a specific format (e.g., JSON, text).
    No longer binds to a socket or listens for connections.
    Should be registered with a SocketServer for message delegation.
    """
    def __init__(self, _id: str, description: str = None, app: Any = None, interface_name: str = None, 
                 message_format: str = "unknown"):
        super().__init__(_id=_id, description=description, app=app, interface_name=interface_name)
        self.message_format = message_format
        self.sub_type = "socket_interface"
        logger.info(f"SocketInterface {self.id} initialized for {message_format} format")

    def can_handle(self, message: str) -> bool:
        """
        Determine if this interface can handle the given message.
        Should be implemented by subclasses (e.g., check if message is JSON).
        """
        # Base implementation - subclasses should override this
        logger.warning(f"Base can_handle called for {self.id} - should be overridden by subclass")
        return False

    async def handle(self, client_id: str, message: str) -> Tuple[int, Any]:
        """
        Handle a message from a client. To be implemented by subclasses.
        
        Returns:
            Tuple[int, Any]: (status_code, result) where result is the actual operation result
        """
        # Base implementation - subclasses should override this
        logger.warning(f"Base handle called for {self.id} - should be overridden by subclass")
        return (StatusCode.FAILURE, None)

    async def _init(self) -> int:
        """Initialize the socket interface."""
        try:
            # Call parent init
            parent_result = await super()._init()
            if parent_result != StatusCode.SUCCESS:
                return parent_result
            
            logger.info(f"SocketInterface {self.id} initialized successfully")
            return StatusCode.SUCCESS
                
        except Exception as e:
            logger.error(f"SocketInterface {self.id} initialization failed: {str(e)}")
            return StatusCode.FAILURE

    async def get_status(self) -> Dict[str, Any]:
        """Get the current status of this socket interface."""
        try:
            logger.debug(f"Getting status for SocketInterface {self.id}")
            
            return {
                'interface_id': self.id,
                'interface_name': self.interface_name,
                'message_format': self.message_format,
                'description': self.description
            }
            
        except Exception as e:
            logger.error(f"Error getting status for SocketInterface {self.id}: {str(e)}")
            return {
                'interface_id': self.id,
                'error': str(e)
            }

    async def destroy(self):
        """Clean up the socket interface."""
        try:
            logger.debug(f"Destroying SocketInterface {self.id}")
            await super().destroy()
            logger.info(f"SocketInterface {self.id} destroyed")
            
        except Exception as e:
            logger.error(f"Error destroying SocketInterface {self.id}: {str(e)}")


class JSONSocketInterface(SocketInterface):
    """
    SocketInterface for handling JSON messages (scenario objects).
    """
    
    # Maximum JSON message size (10MB)
    MAX_JSON_MESSAGE_SIZE = 10 * 1024 * 1024
    
    def __init__(self, _id: str = "json_interface", description: str = None, app: Any = None, 
                 interface_name: str = None):
        super().__init__(
            _id=_id, 
            description=description or "JSON Message Handler", 
            app=app, 
            interface_name=interface_name or "json_handler",
            message_format="json"
        )

    def can_handle(self, message: str) -> bool:
        """
        Check if the message is valid JSON or partial JSON.
        Now supports both complete and incomplete JSON structures for stream processing.
        """
        try:
            # Quick check: must start with JSON markers
            if not message.strip().startswith(('{', '[')):
                return False
            
            # Check if it's complete JSON or partial JSON
            return is_json(message) or is_partial_json(message)
        except Exception:
            return False

    async def handle(self, client_id: str, message: str) -> Tuple[int, Any]:
        """
        Handle JSON messages from scenario objects.
        Note: This method expects a complete JSON message string.
        For reading from streams, use handle_from_stream.
        """
        try:
            logger.debug(f"Processing JSON message from {client_id}")
            
            # Parse JSON message
            message_data = json.loads(message)
            
            # Extract scenario request parameters
            object_id = message_data.get("id")
            object_type = message_data.get("type")
            function_name = message_data.get("function_name")
            args = message_data.get("args", [])
            kwargs = message_data.get("kwargs", {})
            
            if not all([object_id, function_name]):
                logger.error("Missing required parameters in JSON message")
                return (StatusCode.FAILURE, None)
            
            # Process scenario request (similar to old _process_scenario_request)
            if self.app:
                try:
                    sc_obj = await self.app.get_object(_id=object_id, obj_type=object_type)
                    if sc_obj is None:
                        logger.error(f"Object {object_id} of type {object_type} not found")
                        return (StatusCode.FAILURE, None)
                    
                    # Execute function on the object
                    func = getattr(sc_obj, function_name)
                    if asyncio.iscoroutinefunction(func):
                        result = await func(*args, **kwargs)
                    else:
                        result = func(*args, **kwargs)
                    
                    logger.debug(f"JSON message processed successfully: {result}")
                    return (StatusCode.SUCCESS, result)
                    
                except AttributeError as e:
                    logger.error(f"Function {function_name} not found on object {object_id}: {str(e)}")
                    return (StatusCode.FAILURE, None)
            else:
                logger.error("No app context available for JSON message processing")
                return (StatusCode.FAILURE, None)
                
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON from {client_id}: {str(e)}")
            return (StatusCode.FAILURE, None)
        except Exception as e:
            logger.error(f"Error processing JSON message from {client_id}: {str(e)}")
            return (StatusCode.FAILURE, None)

    async def handle_from_stream(self, client_id: str, reader: asyncio.StreamReader) -> Tuple[int, Any]:
        """
        Handle JSON messages by reading from a stream until a complete JSON message is received.
        This method implements the JSON message reading logic with size limits.
        
        Returns:
            Tuple[int, Any]: (status_code, result) where result is the actual operation result
        """
        try:
            logger.debug(f"Reading JSON message from stream for client {client_id}")
            
            # Read JSON message with size limit
            json_message = await self._read_json_message(reader)
            
            if json_message is None:
                logger.error(f"Failed to read valid JSON message from {client_id}")
                return (StatusCode.FAILURE, None)
            
            # Process the complete JSON message
            return await self.handle(client_id, json_message)
            
        except Exception as e:
            logger.error(f"Error handling JSON message from stream for {client_id}: {str(e)}")
            return (StatusCode.FAILURE, None)

    async def _read_json_message(self, reader: asyncio.StreamReader) -> str:
        """
        Read and accumulate JSON message from reader until valid JSON is received.
        
        Criteria:
        1. Message must start with "{"
        2. Read until is_partial_json() returns 'complete'
        3. Maximum message size limit (MAX_JSON_MESSAGE_SIZE)
        4. If max size reached and still not valid JSON, assume it's not a JSON message
        
        Returns:
            str: Complete JSON message string, or None if not valid JSON
        """
        try:
            rx_msg = ""
            total_bytes_read = 0
            
            # Read initial data to check if it's potentially JSON
            initial_data = await reader.read(1024)
            if not initial_data:
                logger.debug("No data available from stream")
                return None
            
            decoded_data = initial_data.decode('utf-8', errors='ignore')
            rx_msg += decoded_data
            total_bytes_read += len(initial_data)
            
            # Quick check: if it doesn't start with JSON markers, exit early
            if not rx_msg.lstrip().startswith(('{', '[')):
                logger.debug("Message does not start with JSON markers, not a JSON message")
                return None
            
            # Continue reading until we have complete JSON or determine it's invalid
            max_iterations = 100  # Prevent infinite loops
            iteration_count = 0
            
            while iteration_count < max_iterations:
                json_status = is_partial_json(rx_msg)
                
                if json_status == 'complete':
                    logger.debug(f"Successfully read complete JSON message ({total_bytes_read} bytes)")
                    return rx_msg
                elif json_status == 'invalid':
                    logger.debug("Data determined to be invalid JSON format")
                    return None
                elif json_status == 'partial':
                    # Need more data, continue reading
                    logger.debug(f"Partial JSON detected, reading more data (current: {total_bytes_read} bytes)")
                    
                    # Check maximum message size before reading more
                    if total_bytes_read > self.MAX_JSON_MESSAGE_SIZE:
                        logger.warning(f"Message size exceeded {self.MAX_JSON_MESSAGE_SIZE} bytes, "
                                     f"assuming it's not a valid JSON message")
                        return None
                    
                    # Read more data
                    data = await reader.read(1024)
                    if not data:
                        # No more data available, but we have partial JSON
                        logger.debug("No more data available, but JSON appears incomplete")
                        return None
                    
                    decoded_data = data.decode('utf-8', errors='ignore')
                    rx_msg += decoded_data
                    total_bytes_read += len(data)
                    
                iteration_count += 1
            
            # If we've hit max iterations, something is wrong
            logger.warning(f"Reached maximum iterations ({max_iterations}) while reading JSON message")
            return None
                
        except UnicodeDecodeError as e:
            logger.error(f"Unicode decode error while reading JSON message: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Error reading JSON message: {str(e)}")
            return None


class TextSocketInterface(SocketInterface):
    """
    SocketInterface for handling text messages (devices).
    """
    def __init__(self, _id: str = "text_interface", description: str = None, app: Any = None, 
                 interface_name: str = None):
        super().__init__(
            _id=_id, 
            description=description or "Text Message Handler", 
            app=app, 
            interface_name=interface_name or "text_handler",
            message_format="text"
        )

    def can_handle(self, message: str) -> bool:
        """
        Check if the message is plain text (not JSON).
        """
        try:
            # If it's valid JSON, we can't handle it
            if is_json(message):
                return False
            # If it's not JSON, it's text
            return True
        except Exception:
            return True  # Assume it's text if we can't determine

    async def handle(self, client_id: str, message: str) -> Tuple[int, Any]:
        """
        Handle text messages from devices.
        """
        try:
            logger.debug(f"Processing text message from {client_id}: {message}")
            
            # Simple text message processing
            # You can extend this to parse specific device protocols
            
            # For now, just log the message and return success
            logger.info(f"Received device message from {client_id}: {message}")
            
            # You could add device-specific logic here:
            # - Parse device commands
            # - Route to specific device handlers
            # - Store messages for later processing
            # - Forward to other services
            
            return (StatusCode.SUCCESS, None)
            
        except Exception as e:
            logger.error(f"Error processing text message from {client_id}: {str(e)}")
            return (StatusCode.FAILURE, None) 