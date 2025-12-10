"""
UserPreferences model for user settings and preferences
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime, timezone


class UserPreferences(BaseModel):
    """
    User preferences model containing user settings like language and timezone
    """

    user_id: int = Field(..., description="Reference to the user ID")
    language: str = Field(default="en", description="User's preferred language code")
    timezone: str = Field(default="UTC", description="User's timezone as IANA identifier (e.g., 'America/New_York', 'Europe/Berlin')")
    timezone_set: bool = Field(default=False, description="Whether user has explicitly set their timezone")

    # Timestamp fields - all stored in UTC
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), description="When preferences were created (UTC)")
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), description="When preferences were last updated (UTC)")

    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }
