"""
Standardized error handling utilities for consistent error management across the application
"""

import logging
from enum import Enum
from typing import Optional, Callable, TypeVar, Union, Awaitable
from functools import wraps
from aiogram.types import Message, CallbackQuery

logger = logging.getLogger(__name__)

T = TypeVar('T')


class ErrorSeverity(Enum):
    """Error severity levels for consistent categorization"""
    LOW = ("low", logging.WARNING, False)  # (level, log_level, notify_user)
    MEDIUM = ("medium", logging.ERROR, True)
    HIGH = ("high", logging.ERROR, True)
    CRITICAL = ("critical", logging.CRITICAL, True)

    def __init__(self, level: str, log_level: int, notify_user: bool):
        self.level = level
        self.log_level = log_level
        self.notify_user = notify_user


class ErrorCategory(Enum):
    """Error categories for better error classification"""
    VALIDATION = "validation"
    DATABASE = "database"
    NETWORK = "network"
    AUTHENTICATION = "authentication"
    AUTHORIZATION = "authorization"
    BUSINESS_LOGIC = "business_logic"
    EXTERNAL_API = "external_api"
    SYSTEM = "system"


class StandardizedError(Exception):
    """
    Base class for standardized application errors

    Provides consistent error handling with categorization, severity levels,
    and user-friendly messages. Supports error chaining and context information.

    Attributes:
        message: Technical error message for logging
        category: Error category for classification
        severity: Error severity level
        user_message: User-friendly message for display
        context: Additional context information
        original_error: Original exception that caused this error

    Examples:
        >>> error = StandardizedError(
        ...     message="Database connection failed",
        ...     category=ErrorCategory.DATABASE,
        ...     severity=ErrorSeverity.HIGH,
        ...     user_message="Service temporarily unavailable"
        ... )
        >>> print(error.user_message)
        Service temporarily unavailable
    """

    def __init__(
        self,
        message: str,
        category: ErrorCategory,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
        user_message: Optional[str] = None,
        context: Optional[dict] = None,
        original_error: Optional[Exception] = None
    ):
        super().__init__(message)
        self.message = message
        self.category = category
        self.severity = severity
        self.user_message = user_message or "Something went wrong. Please try again."
        self.context = context or {}
        self.original_error = original_error


class ErrorHandler:
    """
    Centralized error handling with consistent patterns

    Provides standardized error logging, user notification, and error categorization
    across the entire application. Supports both synchronous and asynchronous operations.

    Features:
        - Automatic error categorization and severity assessment
        - Consistent logging with appropriate levels
        - User-friendly error messages for Telegram
        - Error context preservation and chaining
        - Decorator patterns for common error handling scenarios

    Usage:
        # Direct error handling
        await ErrorHandler.handle_telegram_error(error, message, "user_service")

        # Using decorators
        @database_error_handler
        async def save_user(user):
            # Database operation that might fail
            pass
    """
    
    @staticmethod
    def log_error(
        error: Union[Exception, StandardizedError], 
        context: str,
        extra_context: Optional[dict] = None
    ) -> None:
        """
        Log error with consistent format and appropriate level
        
        Args:
            error: The error to log
            context: Context description
            extra_context: Additional context information
        """
        if isinstance(error, StandardizedError):
            log_level = error.severity.log_level
            log_message = f"[{error.category.value}] {context}: {error.message}"
            if extra_context:
                log_message += f" | Context: {extra_context}"
            if error.original_error:
                log_message += f" | Original: {error.original_error}"
        else:
            log_level = logging.ERROR
            log_message = f"{context}: {error}"
            if extra_context:
                log_message += f" | Context: {extra_context}"
        
        logger.log(log_level, log_message, exc_info=True)
    
    @staticmethod
    async def handle_telegram_error(
        error: Union[Exception, StandardizedError],
        telegram_target: Union[Message, CallbackQuery],
        context: str,
        fallback_message: str = "I'm sorry, something went wrong. Please try again."
    ) -> bool:
        """
        Handle error with Telegram user notification
        
        Args:
            error: The error that occurred
            telegram_target: Message or CallbackQuery to respond to
            context: Context description for logging
            fallback_message: Fallback message if error doesn't have user message
            
        Returns:
            True if user was notified successfully, False otherwise
        """
        # Log the error
        ErrorHandler.log_error(error, context)
        
        # Determine user message
        if isinstance(error, StandardizedError) and error.severity.notify_user:
            user_message = error.user_message
        else:
            user_message = fallback_message
        
        # Send message to user
        try:
            # Import here to avoid circular imports
            from app.utils.telegram_formatter import TelegramFormatter

            # Escape the user message for safe MarkdownV2 parsing
            escaped_message = TelegramFormatter.escape_markdown_v2(user_message)

            if isinstance(telegram_target, Message):
                await telegram_target.answer(escaped_message, parse_mode="MarkdownV2")
            elif isinstance(telegram_target, CallbackQuery) and telegram_target.message:
                await telegram_target.message.answer(escaped_message, parse_mode="MarkdownV2")
            return True
        except Exception as notify_error:
            logger.error(f"Failed to notify user of error: {notify_error}", exc_info=True)
            # Fallback: try sending without MarkdownV2 parsing
            try:
                if isinstance(telegram_target, Message):
                    await telegram_target.answer(user_message)
                elif isinstance(telegram_target, CallbackQuery) and telegram_target.message:
                    await telegram_target.message.answer(user_message)
                return True
            except Exception as fallback_error:
                logger.error(f"Fallback error notification also failed: {fallback_error}")
                return False
    
    @staticmethod
    def create_error_decorator(
        category: ErrorCategory,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
        user_message: Optional[str] = None,
        reraise: bool = True
    ) -> Callable:
        """
        Create a decorator for standardized error handling

        Args:
            category: Error category
            severity: Error severity level
            user_message: Message to show to user
            reraise: Whether to re-raise the error after handling

        Returns:
            Decorator function
        """
        def decorator(func):
            @wraps(func)
            async def wrapper(*args, **kwargs):
                try:
                    return await func(*args, **kwargs)
                except StandardizedError:
                    # Re-raise standardized errors as-is
                    raise
                except Exception as e:
                    # Convert to standardized error
                    standardized_error = StandardizedError(
                        message=str(e),
                        category=category,
                        severity=severity,
                        user_message=user_message,
                        original_error=e
                    )

                    if reraise:
                        raise standardized_error
                    else:
                        ErrorHandler.log_error(standardized_error, func.__name__)
                        return None

            return wrapper
        return decorator


# Pre-configured decorators for common use cases
database_error_handler = ErrorHandler.create_error_decorator(
    category=ErrorCategory.DATABASE,
    severity=ErrorSeverity.HIGH,
    user_message="Database temporarily unavailable. Please try again in a moment."
)

network_error_handler = ErrorHandler.create_error_decorator(
    category=ErrorCategory.NETWORK,
    severity=ErrorSeverity.MEDIUM,
    user_message="Network error occurred. Please check your connection and try again."
)

validation_error_handler = ErrorHandler.create_error_decorator(
    category=ErrorCategory.VALIDATION,
    severity=ErrorSeverity.LOW,
    user_message="Invalid input provided. Please check your request and try again."
)

api_error_handler = ErrorHandler.create_error_decorator(
    category=ErrorCategory.EXTERNAL_API,
    severity=ErrorSeverity.MEDIUM,
    user_message="External service temporarily unavailable. Please try again later."
)


# Common error types
class ValidationError(StandardizedError):
    """Error for validation failures"""
    def __init__(self, message: str, user_message: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.VALIDATION,
            severity=ErrorSeverity.LOW,
            user_message=user_message or "Invalid input provided."
        )


class DatabaseError(StandardizedError):
    """Error for database operations"""
    def __init__(self, message: str, original_error: Optional[Exception] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.DATABASE,
            severity=ErrorSeverity.HIGH,
            user_message="Database temporarily unavailable. Please try again.",
            original_error=original_error
        )


class NetworkError(StandardizedError):
    """Error for network operations"""
    def __init__(self, message: str, original_error: Optional[Exception] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.NETWORK,
            severity=ErrorSeverity.MEDIUM,
            user_message="Network error occurred. Please try again.",
            original_error=original_error
        )


class ExternalAPIError(StandardizedError):
    """Error for external API calls"""
    def __init__(self, message: str, original_error: Optional[Exception] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.EXTERNAL_API,
            severity=ErrorSeverity.MEDIUM,
            user_message="External service temporarily unavailable.",
            original_error=original_error
        )
