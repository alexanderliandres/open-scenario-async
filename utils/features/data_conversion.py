import ast, json
from typing import Any, Union
from utils.features.status_codes import StatusCode

def convert(data: Any) -> Any:
    """
    Convert data to appropriate Python type.
    
    Args:
        data: Data to convert of any type
        
    Returns:
        Converted data in appropriate type (dict, int, float, list, tuple, StatusCode) or original data
    """
    if not data:
        return data
        
    try:
        if isinstance(data, (dict, int, float, list, tuple)):
            return data
            
        str_data = str(data)
        
        # Check for StatusCode first
        if is_status_code(str_data):
            return convert_to_status_code(str_data)
        elif is_json(str_data):
            return json.loads(str_data)
        elif is_int(str_data):
            return int(str_data)
        elif is_float(str_data):
            return float(str_data)
        elif is_list(str_data):
            return ast.literal_eval(str_data)
        elif is_tuple(str_data):
            cleaned = str_data.strip()
            if cleaned.startswith("(") and cleaned.endswith(")"):
                elements = [e.strip() for e in cleaned[1:-1].split(",") if e.strip()]
                return tuple(elements)
        return data
    except Exception:
        return data

def is_status_code(data: Any) -> bool:
    """Check if data represents a StatusCode value."""
    if isinstance(data, StatusCode):
        return True
    try:
        if not isinstance(data, str):
            data = str(data)
        
        # Check if it's a numeric StatusCode value
        if data.isdigit() or (data.startswith('-') and data[1:].isdigit()):
            value = int(data)
            # Check if the value corresponds to any StatusCode
            return value in [code.value for code in StatusCode]
        
        # Check if it's a StatusCode name (e.g., "StatusCode.SUCCESS")
        if data.startswith("StatusCode."):
            status_name = data.replace("StatusCode.", "")
            return hasattr(StatusCode, status_name)
            
        return False
    except Exception:
        return False

def convert_to_status_code(data: Any) -> StatusCode:
    """Convert data to StatusCode if possible."""
    try:
        if isinstance(data, StatusCode):
            return data
            
        str_data = str(data)
        
        # Handle numeric values
        if str_data.isdigit() or (str_data.startswith('-') and str_data[1:].isdigit()):
            value = int(str_data)
            for code in StatusCode:
                if code.value == value:
                    return code
        
        # Handle StatusCode name strings (e.g., "StatusCode.SUCCESS" or "SUCCESS")
        if str_data.startswith("StatusCode."):
            status_name = str_data.replace("StatusCode.", "")
        else:
            status_name = str_data
            
        if hasattr(StatusCode, status_name):
            return getattr(StatusCode, status_name)
            
        return data
    except Exception:
        return data

def is_json(data: Any) -> bool:
    """Check if data is valid JSON or can be parsed as JSON."""
    if isinstance(data, dict):
        return True
    try:
        if not isinstance(data, str):
            data = str(data)
        json.loads(data)
        return True
    except (json.JSONDecodeError, TypeError, ValueError):
        return False

def is_partial_json(data: Any) -> bool:
    """
    Check if data appears to be a partial but valid JSON structure.
    
    Returns:
        bool: True if data appears to be partial JSON, False otherwise
    """
    if isinstance(data, dict):
        return False
    
    try:
        if not isinstance(data, str):
            data = str(data)
        
        # Remove leading/trailing whitespace
        data = data.strip()
        
        if not data:
            return False
        
        # First, try to parse as complete JSON
        try:
            json.loads(data)
            return False  # If it parses successfully, it's complete not partial
        except json.JSONDecodeError:
            pass
        
        # If parsing failed, check if it looks like partial JSON
        if data.startswith('{'):
            # Check for JSON structure indicators
            json_indicators = [
                '"',        # String delimiter
                ':',        # Key-value separator
                ',',        # Value separator
                '[',        # Array start
                ']',        # Array end
                'true',     # Boolean true
                'false',    # Boolean false
                'null',     # Null value
            ]
            
            # Count braces to check structure balance
            open_braces = data.count('{')
            close_braces = data.count('}')
            open_brackets = data.count('[')
            close_brackets = data.count(']')
            
            # If we have any JSON indicators, it's likely partial JSON
            has_json_indicators = any(indicator in data for indicator in json_indicators)
            
            # Check if braces/brackets are unbalanced (indicating incomplete)
            unbalanced_braces = open_braces > close_braces
            unbalanced_brackets = open_brackets > close_brackets
            
            # Additional checks for JSON-like patterns
            has_quoted_strings = '"' in data and data.count('"') >= 2
            has_key_value_pattern = ':' in data and '"' in data
            
            if has_json_indicators and (unbalanced_braces or unbalanced_brackets or has_key_value_pattern):
                return True
            
            # If it starts with { but has no JSON indicators, it might not be JSON
            if not has_json_indicators:
                return False
                
        elif data.startswith('['):
            # Handle JSON arrays
            open_brackets = data.count('[')
            close_brackets = data.count(']')
            
            if open_brackets > close_brackets:
                return True
            else:
                return False
        
        # If it doesn't start with { or [, it's not JSON
        return False
        
    except Exception:
        return False

def is_list(data: Any) -> bool:
    """Check if data is a list or represents a Python list."""
    if isinstance(data, list):
        return True
    try:
        if not isinstance(data, str):
            data = str(data)
        # Check if it looks like a list representation
        data = data.strip()
        if data.startswith('[') and data.endswith(']'):
            # Try to safely evaluate as literal
            import ast
            ast.literal_eval(data)
            return True
    except (ValueError, SyntaxError, TypeError):
        pass
    return False

def is_tuple(data: Any) -> bool:
    """Check if data is a tuple or represents a Python tuple."""
    if isinstance(data, tuple):
        return True
    try:
        if not isinstance(data, str):
            data = str(data)
        cleaned = data.strip()
        if cleaned.startswith("(") and cleaned.endswith(")"):
            elements = [e.strip() for e in cleaned[1:-1].split(",")]
            return bool(elements)
        return False
    except Exception:
        return False

def is_int(data: Any) -> bool:
    """Check if data is an integer or can be converted to one."""
    if isinstance(data, int) and not isinstance(data, bool):
        return True
    try:
        if not isinstance(data, str):
            data = str(data)
        int(data)
        return True
    except (ValueError, TypeError):
        return False

def is_float(data: Any) -> bool:
    """Check if data is a float or can be converted to one."""
    if isinstance(data, float):
        return True
    try:
        if not isinstance(data, str):
            data = str(data)
        float(data)
        return not is_int(data)  # Avoid converting integers to float
    except (ValueError, TypeError):
        return False
