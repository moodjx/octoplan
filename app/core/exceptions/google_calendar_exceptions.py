"""
Google Calendar specific exceptions for error handling and flow control
"""

from typing import Optional


class GoogleCalendarError(Exception):
    """Base exception for Google Calendar related errors"""
    
    def __init__(self, message: str, user_id: Optional[int] = None):
        self.message = message
        self.user_id = user_id
        super().__init__(message)


class GoogleCalendarCredentialsNotFoundError(GoogleCalendarError):
    """
    Exception raised when Google Calendar credentials are not found for a user.
    This error should trigger the Google Calendar onboarding flow.
    """
    
    def __init__(self, user_id: int, message: Optional[str] = None):
        self.user_id = user_id
        default_message = f"Google Calendar credentials not found for user {user_id}. Setup required."
        super().__init__(message or default_message, user_id)


class GoogleCalendarCredentialsInactiveError(GoogleCalendarError):
    """
    Exception raised when Google Calendar credentials are inactive or expired.
    This error should trigger the Google Calendar reconnection flow.
    """
    
    def __init__(self, user_id: int, message: Optional[str] = None):
        self.user_id = user_id
        default_message = f"Google Calendar credentials are inactive for user {user_id}. Reconnection required."
        super().__init__(message or default_message, user_id)


class GoogleCalendarAPIError(GoogleCalendarError):
    """
    Exception raised when Google Calendar API calls fail.
    This is for actual API errors, not credential issues.
    """
    
    def __init__(self, message: str, user_id: Optional[int] = None, api_error: Optional[Exception] = None):
        self.api_error = api_error
        super().__init__(message, user_id)
