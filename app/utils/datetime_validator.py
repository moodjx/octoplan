"""
Datetime validation and parsing utilities for ensuring consistent datetime formats
"""

import re
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, Union
import logging

logger = logging.getLogger(__name__)


class DateTimeValidator:
    """
    Utility class for validating and converting datetime strings to ISO format
    """
    
    # ISO datetime format pattern
    ISO_DATETIME_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$')
    
    # Natural language patterns that should be rejected
    NATURAL_LANGUAGE_PATTERNS = [
        r'today',
        r'tomorrow',
        r'yesterday',
        r'this\s+\w+',
        r'next\s+\w+',
        r'last\s+\w+',
        r'\d+\s*(am|pm)',
        r'at\s+\d+',
        r'in\s+\d+',
        r'minutes?\s+later',
        r'hours?\s+later',
        r'days?\s+later',
        r'noon',
        r'midnight',
        r'morning',
        r'afternoon',
        r'evening',
        r'night'
    ]
    
    @classmethod
    def is_valid_iso_datetime(cls, datetime_str: str) -> bool:
        """
        Check if a string is in valid ISO datetime format (YYYY-MM-DDTHH:MM:SS)
        
        Args:
            datetime_str: String to validate
            
        Returns:
            True if valid ISO format, False otherwise
        """
        if not isinstance(datetime_str, str):
            return False
            
        # Check pattern match
        if not cls.ISO_DATETIME_PATTERN.match(datetime_str):
            return False
            
        # Try to parse to ensure it's a valid datetime
        try:
            datetime.fromisoformat(datetime_str)
            return True
        except ValueError:
            return False
    
    @classmethod
    def contains_natural_language(cls, datetime_str: str) -> bool:
        """
        Check if a datetime string contains natural language that should be rejected
        
        Args:
            datetime_str: String to check
            
        Returns:
            True if contains natural language, False otherwise
        """
        if not isinstance(datetime_str, str):
            return False
            
        datetime_lower = datetime_str.lower()
        
        for pattern in cls.NATURAL_LANGUAGE_PATTERNS:
            if re.search(pattern, datetime_lower):
                return True
                
        return False
    
    @classmethod
    def validate_datetime_parameter(cls, param_name: str, param_value: Any) -> tuple[bool, Optional[str]]:
        """
        Validate a datetime parameter
        
        Args:
            param_name: Name of the parameter being validated
            param_value: Value to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        if param_value is None:
            return True, None
            
        if not isinstance(param_value, str):
            return False, f"{param_name} must be a string in ISO format (YYYY-MM-DDTHH:MM:SS)"
        
        # Check for natural language
        if cls.contains_natural_language(param_value):
            return False, (
                f"{param_name} contains natural language '{param_value}'. "
                f"Must use ISO format (YYYY-MM-DDTHH:MM:SS). "
                f"Example: '2025-07-23T19:00:00' for 7pm today"
            )
        
        # Check ISO format
        if not cls.is_valid_iso_datetime(param_value):
            return False, (
                f"{param_name} '{param_value}' is not in valid ISO format. "
                f"Required format: YYYY-MM-DDTHH:MM:SS. "
                f"Example: '2025-07-23T19:00:00'"
            )
        
        return True, None
    
    @classmethod
    def validate_tool_parameters(cls, tool_name: str, parameters: Dict[str, Any]) -> tuple[bool, Optional[str]]:
        """
        Validate all datetime parameters in a tool call
        
        Args:
            tool_name: Name of the tool being called
            parameters: Dictionary of parameters
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Define datetime parameters for each tool
        datetime_params = {
            'create_event': ['start_datetime', 'end_datetime'],
            'update_event': ['start_datetime', 'end_datetime'],
            'get_events_range': ['start_datetime', 'end_datetime'],
            'create_recurring_event': ['start_datetime', 'end_datetime', 'until_date'],
            'check_availability': ['start_datetime', 'end_datetime']
        }
        
        if tool_name not in datetime_params:
            # No datetime validation needed for this tool
            return True, None
        
        for param_name in datetime_params[tool_name]:
            if param_name in parameters:
                is_valid, error_msg = cls.validate_datetime_parameter(param_name, parameters[param_name])
                if not is_valid:
                    logger.warning(f"Datetime validation failed for {tool_name}.{param_name}: {error_msg}")
                    return False, error_msg
        
        return True, None
    
    @classmethod
    def get_datetime_format_hint(cls, user_request: str) -> str:
        """
        Generate a helpful hint for datetime formatting based on user request
        
        Args:
            user_request: The original user request
            
        Returns:
            Formatted hint string
        """
        hints = []
        
        if 'today' in user_request.lower():
            hints.append("For 'today', use today's date like '2025-07-23T19:00:00'")
        
        if 'tomorrow' in user_request.lower():
            hints.append("For 'tomorrow', use tomorrow's date like '2025-07-24T09:00:00'")
        
        if re.search(r'\d+\s*(am|pm)', user_request.lower()):
            hints.append("Convert times: 7pm = T19:00:00, 9am = T09:00:00")
        
        if 'minutes' in user_request.lower():
            hints.append("For duration, calculate end time: 15 minutes after 7pm = T19:15:00")
        
        base_hint = "Use ISO format: YYYY-MM-DDTHH:MM:SS (e.g., '2025-07-23T19:00:00')"
        
        if hints:
            return f"{base_hint}. {' '.join(hints)}"
        
        return base_hint


class DateTimeFormatError(Exception):
    """Exception raised when datetime format validation fails"""
    
    def __init__(self, message: str, parameter_name: str = None, parameter_value: str = None):
        self.parameter_name = parameter_name
        self.parameter_value = parameter_value
        super().__init__(message)
