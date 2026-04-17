from enum import IntEnum

class StatusCode(IntEnum):
    """
    Status codes for operations in the SCENARIO framework.
    
    These codes provide a standardized way to indicate the success or failure of operations.
    """
    SUCCESS = 1000
    FAILURE = 500
    ERROR = 500
    TIMEOUT = 408
    NOT_FOUND = 404
    INVALID_ARGUMENT = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    INTERNAL_ERROR = 500
    NOT_IMPLEMENTED = 501
    SERVICE_UNAVAILABLE = 503 