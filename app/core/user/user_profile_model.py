"""
UserProfile model that aggregates user data, preferences, and OAuth credentials
"""

from pydantic import BaseModel, Field
from typing import Optional

from .user_model import TlgUser
from app.core.preferences.preferences_model import UserPreferences
from app.core.oauth.google_calendar_model import GoogleCalendarCredentials


class UserProfile(BaseModel):
    """
    Aggregated user profile containing all user-related data
    
    This model combines:
    - User basic information (TlgUser)
    - User preferences including timezone (UserPreferences)  
    - Google Calendar OAuth credentials (GoogleCalendarCredentials)
    
    SECURITY NOTE: OAuth credentials are included but should be handled carefully.
    Never pass the full profile to LLM context - extract only non-sensitive data.
    """

    user: TlgUser = Field(..., description="Basic user information")
    preferences: Optional[UserPreferences] = Field(default=None, description="User preferences including timezone")
    google_calendar_credentials: Optional[GoogleCalendarCredentials] = Field(default=None, description="Google Calendar OAuth credentials")

    # Computed properties for convenience
    @property
    def user_id(self) -> int:
        """Get user ID from the user object"""
        return self.user.id

    @property
    def has_timezone_set(self) -> bool:
        """Check if user has timezone configured"""
        return self.preferences is not None and self.preferences.timezone_set

    @property
    def has_google_calendar(self) -> bool:
        """Check if user has Google Calendar connected"""
        # Check both the user's connection flag and the presence of active credentials
        user_flag_connected = self.user.google_calendar_connected
        credentials_active = (
            self.google_calendar_credentials is not None
            and self.google_calendar_credentials.is_active
        )

        # User is considered connected if either:
        # 1. The user flag indicates connection (primary source of truth)
        # 2. Active credentials exist (fallback for existing users)
        return user_flag_connected or credentials_active

    @property
    def timezone(self) -> str:
        """Get user's timezone, defaulting to UTC"""
        if self.preferences and self.preferences.timezone_set:
            return self.preferences.timezone
        return "UTC"

    @property
    def language(self) -> str:
        """Get user's preferred language"""
        if self.preferences:
            return self.preferences.language
        return self.user.language_code or "en"

    def to_llm_safe_context(self) -> dict:
        """
        Convert to LLM-safe context dictionary
        
        SECURITY: This method excludes all OAuth credentials and sensitive data.
        Only includes information safe to pass to LLM context.
        
        Returns:
            Dictionary with LLM-safe user context
        """
        context = {
            "user_id": self.user_id,
            "first_name": self.user.first_name,
            "last_name": self.user.last_name,
            "username": self.user.username,
            "language": self.language,
            "has_timezone_set": self.has_timezone_set,
            "has_google_calendar": self.has_google_calendar,
        }

        if self.has_timezone_set:
            context.update({
                "timezone": self.timezone,
                "timezone_set": True
            })

        return context

    def needs_google_calendar_setup(self) -> bool:
        """
        Check if user needs Google Calendar setup

        Returns:
            True if user has timezone set but no Google Calendar credentials
            Note: Google Calendar is now mandatory for full onboarding
        """
        return self.has_timezone_set and not self.has_google_calendar

    def is_fully_onboarded(self) -> bool:
        """
        Check if user has completed full onboarding

        Returns:
            True if user has both timezone and Google Calendar set up
            Note: Google Calendar is now mandatory for full onboarding
        """
        return self.has_timezone_set and self.has_google_calendar

    def requires_google_calendar_for_operation(self) -> bool:
        """
        Check if user needs Google Calendar for any operation

        Returns:
            True if user doesn't have Google Calendar credentials
            Note: Google Calendar is now mandatory for all operations
        """
        return not self.has_google_calendar

    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }
