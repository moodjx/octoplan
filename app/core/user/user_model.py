"""
TlgUser model for Telegram user data
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime, timezone


class TlgUser(BaseModel):
    """
    Telegram user model containing user identifying values
    """

    id: int = Field(..., description="Unique identifier for this user")
    is_bot: bool = Field(default=False, description="True if this user is a bot")
    first_name: str = Field(..., description="User's first name")
    last_name: Optional[str] = Field(default=None, description="User's last name")
    username: Optional[str] = Field(default=None, description="User's username")
    language_code: Optional[str] = Field(default=None, description="IETF language tag of the user's language")

    # Google Calendar connection status
    google_calendar_connected: bool = Field(default=False, description="Whether user has successfully connected their Google Calendar")

    # Timestamp fields - all stored in UTC
    last_seen: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), description="Last time user was seen (UTC)")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), description="When user was first created (UTC)")
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), description="When user was last updated (UTC)")

    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }
