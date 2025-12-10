"""
Persistent conversation message models for MongoDB storage.

These models represent conversation messages stored in MongoDB, separate from
the in-memory ConversationSession used by LLMSpire.

Architecture:
- ConversationMessage: Individual message in a conversation (user or assistant)
- Stored in MongoDB 'conversation_messages' collection
- Loaded on-demand by LLMSpire via DBSpire
- No expiration - messages persist indefinitely
"""
from __future__ import annotations

from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
from pydantic import BaseModel, Field


class ConversationMessage(BaseModel):
    """Persistent conversation message stored in MongoDB.
    
    Each message represents a single turn in the conversation (user or assistant).
    Messages are loaded on-demand to provide context to the LLM.
    
    NOTE: This is distinct from TlgMessage (Telegram messages) and the in-memory
    ConversationMessage in chat_session_model.py.
    """
    user_id: int = Field(..., description="User ID who owns this conversation")
    chat_id: int = Field(..., description="Telegram chat ID where this conversation belongs")
    role: str = Field(..., description="Message role: 'user' or 'assistant'")
    content: str = Field(..., description="Message text content")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="When the message was created"
    )
    function_calls: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="Function calls made by the assistant (if any)"
    )
    tool_results: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="Results from tool executions (if any)"
    )
    
    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }
    
    def to_gemini_format(self) -> Dict[str, str]:
        """Convert to Gemini API format for chat history."""
        return {
            "role": "model" if self.role == "assistant" else "user",
            "text": self.content
        }


class ConversationSummary(BaseModel):
    """Summary of old conversation messages to reduce context size.
    
    When conversation history grows too large, old messages are summarized
    to provide context without overwhelming the LLM's context window.
    """
    user_id: int = Field(..., description="User ID who owns this conversation")
    chat_id: int = Field(..., description="Telegram chat ID")
    summary_text: str = Field(..., description="Summarized conversation content")
    message_count: int = Field(..., description="Number of messages summarized")
    start_time: datetime = Field(..., description="Timestamp of first message in summary")
    end_time: datetime = Field(..., description="Timestamp of last message in summary")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="When the summary was created"
    )
    
    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }

