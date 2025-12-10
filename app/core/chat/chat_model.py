"""
TlgChat model for Telegram chat data
"""

from pydantic import BaseModel, Field
from typing import Optional, Literal


class TlgChat(BaseModel):
    """
    Telegram chat model - a user can have one or many chats
    """
    
    id: int = Field(..., description="Unique identifier for this chat")
    type: Literal["private", "group", "supergroup", "channel"] = Field(..., description="Type of chat")
    title: Optional[str] = Field(default=None, description="Title for supergroups, channels and group chats")
    username: Optional[str] = Field(default=None, description="Username for private chats, supergroups and channels")
    first_name: Optional[str] = Field(default=None, description="First name of the other party in a private chat")
    last_name: Optional[str] = Field(default=None, description="Last name of the other party in a private chat")
    
    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }
