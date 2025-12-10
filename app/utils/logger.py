"""
Standardized logging utilities for consistent logging patterns across the application
"""

import logging
from typing import Optional, Dict, Any, Union
from enum import Enum


class LogContext(Enum):
    """Standard log contexts for consistent categorization"""
    USER_ACTION = "user_action"
    DATABASE = "database"
    CACHE = "cache"
    API_CALL = "api_call"
    AUTHENTICATION = "auth"
    BUSINESS_LOGIC = "business"
    SYSTEM = "system"
    PERFORMANCE = "performance"


class StandardLogger:
    """
    Standardized logger with consistent patterns for different types of operations
    
    Provides consistent logging formats, appropriate log levels, and structured
    context information across the entire application.
    
    Features:
        - Consistent message formatting
        - Automatic context inclusion
        - Appropriate log level selection
        - Performance timing support
        - User action tracking
        - Error context preservation
    """
    
    def __init__(self, name: str):
        """
        Initialize standardized logger

        Args:
            name: Logger name (typically __name__)
        """
        self.logger = logging.getLogger(name)

    # Provide standard logging methods for backward compatibility
    def debug(self, message: str, *args, **kwargs) -> None:
        """Standard debug logging"""
        kwargs.setdefault('stacklevel', 2)
        self.logger.debug(message, *args, **kwargs)

    def info(self, message: str, *args, **kwargs) -> None:
        """Standard info logging"""
        kwargs.setdefault('stacklevel', 2)
        self.logger.info(message, *args, **kwargs)

    def warning(self, message: str, *args, **kwargs) -> None:
        """Standard warning logging"""
        kwargs.setdefault('stacklevel', 2)
        self.logger.warning(message, *args, **kwargs)

    def error(self, message: str, *args, **kwargs) -> None:
        """Standard error logging"""
        kwargs.setdefault('stacklevel', 2)
        self.logger.error(message, *args, **kwargs)

    def critical(self, message: str, *args, **kwargs) -> None:
        """Standard critical logging"""
        kwargs.setdefault('stacklevel', 2)
        self.logger.critical(message, *args, **kwargs)
    
    def info_operation(
        self,
        operation: str,
        context: LogContext = LogContext.SYSTEM,
        details: Optional[Dict[str, Any]] = None,
        user_id: Optional[int] = None
    ) -> None:
        """
        Log successful operations with consistent formatting

        Args:
            operation: Description of the operation
            context: Operation context category
            details: Additional operation details
            user_id: User ID if operation is user-specific
        """
        message = f"[{context.value}] {operation}"

        if user_id:
            message = f"User {user_id}: {message}"

        if details:
            detail_str = ", ".join(f"{k}={v}" for k, v in details.items())
            message = f"{message} ({detail_str})"

        self.logger.info(message, stacklevel=2)
    
    def debug_operation(
        self,
        operation: str,
        context: LogContext = LogContext.SYSTEM,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Log debug information with consistent formatting

        Args:
            operation: Description of the operation
            context: Operation context category
            details: Additional debug details
        """
        message = f"[{context.value}] {operation}"

        if details:
            detail_str = ", ".join(f"{k}={v}" for k, v in details.items())
            message = f"{message} ({detail_str})"

        self.logger.debug(message, stacklevel=2)
    
    def warning_operation(
        self,
        operation: str,
        issue: str,
        context: LogContext = LogContext.SYSTEM,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Log warnings with consistent formatting

        Args:
            operation: Description of the operation
            issue: Description of the issue
            context: Operation context category
            details: Additional warning details
        """
        message = f"[{context.value}] {operation}: {issue}"

        if details:
            detail_str = ", ".join(f"{k}={v}" for k, v in details.items())
            message = f"{message} ({detail_str})"

        self.logger.warning(message, stacklevel=2)
    
    def error_operation(
        self,
        operation: str,
        error: Union[str, Exception],
        context: LogContext = LogContext.SYSTEM,
        details: Optional[Dict[str, Any]] = None,
        include_traceback: bool = True
    ) -> None:
        """
        Log errors with consistent formatting and optional traceback

        Args:
            operation: Description of the operation that failed
            error: Error message or exception
            context: Operation context category
            details: Additional error details
            include_traceback: Whether to include full traceback
        """
        error_msg = str(error)
        message = f"[{context.value}] {operation} failed: {error_msg}"

        if details:
            detail_str = ", ".join(f"{k}={v}" for k, v in details.items())
            message = f"{message} ({detail_str})"

        self.logger.error(message, exc_info=include_traceback if isinstance(error, Exception) else False, stacklevel=2)
    
    def user_action(
        self,
        user_id: int,
        action: str,
        details: Optional[Dict[str, Any]] = None,
        success: bool = True
    ) -> None:
        """
        Log user actions with consistent formatting

        Args:
            user_id: User ID
            action: Action description
            details: Additional action details
            success: Whether the action was successful
        """
        status = "completed" if success else "failed"
        message = f"User {user_id}: {action} {status}"

        if details:
            detail_str = ", ".join(f"{k}={v}" for k, v in details.items())
            message = f"{message} ({detail_str})"

        if success:
            self.logger.info(f"[{LogContext.USER_ACTION.value}] {message}", stacklevel=2)
        else:
            self.logger.warning(f"[{LogContext.USER_ACTION.value}] {message}", stacklevel=2)
    
    def database_operation(
        self,
        operation: str,
        collection: str,
        success: bool = True,
        details: Optional[Dict[str, Any]] = None,
        error: Optional[Exception] = None
    ) -> None:
        """
        Log database operations with consistent formatting

        Args:
            operation: Database operation (create, read, update, delete)
            collection: Database collection/table name
            success: Whether the operation was successful
            details: Additional operation details
            error: Exception if operation failed
        """
        message = f"{operation} in {collection}"

        if details:
            detail_str = ", ".join(f"{k}={v}" for k, v in details.items())
            message = f"{message} ({detail_str})"

        if success:
            self.logger.debug(f"[{LogContext.DATABASE.value}] {message}", stacklevel=2)
        else:
            error_msg = f": {error}" if error else ""
            self.logger.error(f"[{LogContext.DATABASE.value}] {message} failed{error_msg}",
                            exc_info=error is not None, stacklevel=2)
    
    def cache_operation(
        self,
        operation: str,
        key: str,
        hit: Optional[bool] = None,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Log cache operations with consistent formatting

        Args:
            operation: Cache operation (get, set, delete, clear)
            key: Cache key
            hit: Whether it was a cache hit (for get operations)
            details: Additional operation details
        """
        message = f"{operation} key '{key}'"

        if hit is not None:
            status = "hit" if hit else "miss"
            message = f"{message} ({status})"

        if details:
            detail_str = ", ".join(f"{k}={v}" for k, v in details.items())
            message = f"{message} - {detail_str}"

        self.logger.debug(f"[{LogContext.CACHE.value}] {message}", stacklevel=2)
    
    def api_call(
        self,
        service: str,
        endpoint: str,
        success: bool = True,
        response_time_ms: Optional[float] = None,
        details: Optional[Dict[str, Any]] = None,
        error: Optional[Exception] = None
    ) -> None:
        """
        Log API calls with consistent formatting

        Args:
            service: External service name
            endpoint: API endpoint
            success: Whether the call was successful
            response_time_ms: Response time in milliseconds
            details: Additional call details
            error: Exception if call failed
        """
        message = f"{service} {endpoint}"

        timing_info = []
        if response_time_ms is not None:
            timing_info.append(f"time={response_time_ms:.2f}ms")

        if details:
            timing_info.extend(f"{k}={v}" for k, v in details.items())

        if timing_info:
            message = f"{message} ({', '.join(timing_info)})"

        if success:
            self.logger.info(f"[{LogContext.API_CALL.value}] {message}", stacklevel=2)
        else:
            error_msg = f": {error}" if error else ""
            self.logger.error(f"[{LogContext.API_CALL.value}] {message} failed{error_msg}",
                            exc_info=error is not None, stacklevel=2)


def get_logger(name: str) -> StandardLogger:
    """
    Get a standardized logger instance
    
    Args:
        name: Logger name (typically __name__)
        
    Returns:
        StandardLogger instance
    """
    return StandardLogger(name)


# Convenience function for backward compatibility
def get_standard_logger(name: str) -> StandardLogger:
    """Alias for get_logger for backward compatibility"""
    return get_logger(name)
