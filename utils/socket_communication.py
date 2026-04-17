import socket, logging, json, asyncio
from utils.features.data_conversion import convert, is_json
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger

logger = setup_logger(__name__)

async def receive_message(reader, timeout: float = 5.0):
    """Asynchronously receive a message from a StreamReader
    
    Args:
        reader: StreamReader to read from
        timeout: Maximum time to wait for a message in seconds (default: 30.0)
        
    Returns:
        str: The received message
        
    Raises:
        asyncio.TimeoutError: If no message is received within the timeout period
    """
    try:
        # Wait for first chunk with timeout
        temp = await asyncio.wait_for(reader.read(1024), timeout=timeout)
        msg = temp.decode()
        logger.debug(f"Received message: {msg}")

        if msg.strip().startswith("{"):
            while not is_json(msg):
                # Wait for additional chunks with timeout
                temp = await asyncio.wait_for(reader.read(1024), timeout=timeout)
                msg += temp.decode()

        return msg
    except asyncio.TimeoutError:
        logger.error(f"Timeout waiting for message after {timeout} seconds")
        return StatusCode.FAILURE
    except Exception as e:
        logger.error(f"Error receiving message: {str(e)}")
        raise

async def send(data=None, ip=None, port=None, domain_name=None, convert_response=False):
    """Asynchronously send data over a TCP socket"""
    try:
        to_addr = ip if ip is not None else domain_name

        if to_addr is not None:
            reader, writer = await asyncio.open_connection(to_addr, int(port))
            logger.debug(f"Sending data: {data}")
            if isinstance(data, dict):
                data = json.dumps(data)

            
            writer.write(data.encode())
            await writer.drain()
            
            response = await receive_message(reader)
            logger.debug(f"Received response: {response}")
            
            if convert_response:
                response = convert(response)

            writer.close()
            await writer.wait_closed()

            return response

    except Exception as e:
        logger.error(f"Socket send error to {ip}: {str(e)}")
        raise Exception(f"Send operation could not be executed to {ip}")

def get_ip_address(interface: str = None, dns_server: str = '8.8.8.8') -> str:
    try:
        if interface is not None:
            import netifaces
            addrs = netifaces.ifaddresses(interface)
            if netifaces.AF_INET in addrs:
                return addrs[netifaces.AF_INET][0]['addr']
            raise ValueError(f"No IPv4 address found for interface '{interface}'")

        # Create a temporary socket connection to get network IP
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Connect to DNS server but no packets are sent
        s.connect((dns_server, 80))
        # Get the network IP address from socket
        ip = s.getsockname()[0]
        s.close()

        # Filter out localhost/private IPs
        if ip.startswith(('127.', '10.', '172.16.', '192.168.')):
            # Try getting network interfaces
            try:
                import netifaces
                for iface in netifaces.interfaces():
                    addrs = netifaces.ifaddresses(iface)
                    if netifaces.AF_INET in addrs:
                        for addr in addrs[netifaces.AF_INET]:
                            ip_addr = addr['addr']
                            if not ip_addr.startswith(('127.', '169.254.')):
                                return ip_addr
            except ImportError:
                logger.debug("netifaces module not available, using socket method")
                pass

        logger.debug(f"Network IP address: {ip}")
        return ip

    except Exception as e:
        logger.error(f"Error getting network IP address: {str(e)}")
        if 's' in locals():  # Ensure socket is closed even if error occurs
            s.close()
        return None