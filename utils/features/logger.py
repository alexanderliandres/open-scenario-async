import logging
import sys

class ColoredFormatter(logging.Formatter):
    """Custom formatter with colored output for different log levels."""
    
    # ANSI color codes
    COLORS = {
        'DEBUG': '\033[36m',     # Cyan
        'INFO': '\033[32m',      # Green
        'WARNING': '\033[33m',   # Yellow
        'ERROR': '\033[31m',     # Red
        'CRITICAL': '\033[35m',  # Magenta
        'RESET': '\033[0m'       # Reset
    }
    
    def format(self, record):
        # Get the color for this log level
        color = self.COLORS.get(record.levelname.strip(self.COLORS['RESET']), '')
        reset = self.COLORS['RESET']

        # Store original message and levelname
        orig_msg = record.msg
        orig_levelname = record.levelname

        # Add color to just the message and levelname
        record.msg = f"{color}{record.msg}{reset}"
        record.levelname = f"{color}{record.levelname}{reset}"

        # Format the record
        formatted_msg = super().format(record)

        # Restore original values
        record.msg = orig_msg
        record.levelname = orig_levelname

        return formatted_msg

def setup_logger(name, level=logging.DEBUG):
    """Set up a logger with colored output."""
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    # Create console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    
    # Create formatter
    formatter = ColoredFormatter(
        '%(asctime)s.%(msecs)03d - %(levelname)s - %(name)s.%(funcName)s (%(lineno)d) - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Add formatter to console handler
    console_handler.setFormatter(formatter)
    
    # Add console handler to logger
    logger.addHandler(console_handler)
    
    return logger 