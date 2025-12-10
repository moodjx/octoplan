"""
Conversation session models for LLM conversation management.

These models represent the LLM conversation session state and message history
used by LLMSpire for managing conversations with the Gemini API.

NOTE: This is distinct from TlgChat which represents Telegram chat contexts.
- TlgChat = Telegram chat (where the conversation happens on Telegram platform)
- ConversationSession = LLM conversation session (AI dialogue with context and history)
"""
from __future__ import annotations

from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel, Field


class ConversationMessage(BaseModel):
    """Represents a message in an LLM conversation.

    This model stores both user and model messages in the conversation history,
    including any function calls and tool results for multi-turn conversations.

    NOTE: This is distinct from TlgMessage which represents Telegram messages.
    """
    role: str = Field(..., description="Message role: 'user' or 'model'")
    text: str = Field(..., description="Message text content")
    timestamp: datetime = Field(..., description="When the message was created")
    function_calls: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="Function calls made by the model (if any)"
    )
    tool_results: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="Results from tool executions (if any)"
    )

    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }


class ConversationSession(BaseModel):
    """Represents an LLM conversation session with message history and Gemini chat persistence.

    Each user-chat combination has its own conversation session that maintains:
    - Message history for context
    - Gemini chat object for API continuity
    - MCP client for tool execution (reused across tool calls)
    - Session lifecycle timestamps

    Sessions are keyed by "{user_id}:{chat_id}" where chat_id refers to the Telegram chat ID.
    Sessions expire after inactivity to manage memory.

    NOTE: This is distinct from TlgChat which represents Telegram chat contexts.
    - chat_id field here refers to the Telegram chat ID (from TlgChat.id)
    - This session tracks the LLM conversation state, not the Telegram chat metadata
    """
    user_id: int = Field(..., description="User ID who owns this session")
    chat_id: int = Field(..., description="Telegram chat ID where this session belongs (references TlgChat.id)")
    messages: List[ConversationMessage] = Field(
        default_factory=list,
        description="Conversation history (user and model messages)"
    )
    created_at: datetime = Field(..., description="When the session was created")
    updated_at: datetime = Field(..., description="When the session was last updated")
    expires_at: datetime = Field(..., description="When the session expires")
    gemini_chat: Optional[Any] = Field(
        default=None,
        description="Gemini chat object for API continuity (not serialized)"
    )
    mcp_client: Optional[Any] = Field(
        default=None,
        description="MCP client for tool execution (reused across tool calls, not serialized)"
    )

    model_config = {
        "arbitrary_types_allowed": True,  # Allow storing the Gemini chat and MCP client objects
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }

