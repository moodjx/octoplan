"""
TlgMessage model for Telegram message data
"""

from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


class TlgMessage(BaseModel):
    """
    Telegram message model - a chat can have one or many messages
    """

    message_id: int = Field(..., description="Unique message identifier inside this chat")
    chat_id: int = Field(..., description="Reference to the chat ID where this message belongs")
    from_user_id: int = Field(..., description="Reference to the user ID who sent this message")
    date: datetime = Field(..., description="Date the message was sent")
    text: Optional[str] = Field(default=None, description="For text messages, the actual UTF-8 text of the message")
    is_bot_message: bool = Field(default=False, description="True if this message is from the bot, False if from user")
    
    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }
