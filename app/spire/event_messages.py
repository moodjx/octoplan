"""Typed event bus message models for Spire communication.

This module defines Pydantic models for all event bus messages to ensure
type safety and clear contracts between Spires. All Spires should use these
typed models instead of raw dictionaries or Telegram objects.

Design principles:
- Extract only necessary fields from external objects (e.g., Telegram messages)
- Use Pydantic models for validation and type safety
- Document the purpose and contract of each message type
- Keep messages focused and minimal
"""
from __future__ import annotations

from typing import Optional, Any, List, Dict
from datetime import datetime
from pydantic import BaseModel, Field


# ============================================================================
# Telegram Message Events
# ============================================================================

class TelegramMessageReceived(BaseModel):
    """Message published when a Telegram text message is received.

    This is the standardized format for incoming Telegram messages on the event bus.
    TelegramSpire extracts these fields from aiogram.types.Message and publishes them.

    Note: All required fields are validated by Pydantic at construction time.
    Once an instance is created, all required fields are guaranteed to be present and valid.
    """
    message_id: int = Field(..., description="Telegram message ID")
    chat_id: int = Field(..., description="Telegram chat ID")
    user_id: int = Field(..., description="Telegram user ID who sent the message")
    text: str = Field(..., min_length=1, description="Message text content (non-empty)")
    date: datetime = Field(..., description="When the message was sent")

    # User information (for user identification)
    user_is_bot: bool = Field(default=False, description="Whether the user is a bot")
    user_first_name: str = Field(..., description="User's first name")
    user_last_name: Optional[str] = Field(default=None, description="User's last name")
    user_username: Optional[str] = Field(default=None, description="User's username")
    user_language_code: Optional[str] = Field(default=None, description="User's language code")

    # Chat information (for chat saving)
    chat_type: str = Field(..., description="Type of chat (private, group, etc.)")
    chat_title: Optional[str] = Field(default=None, description="Chat title if applicable")
    chat_username: Optional[str] = Field(default=None, description="Chat username if applicable")
    chat_first_name: Optional[str] = Field(default=None, description="Chat first name for private chats")
    chat_last_name: Optional[str] = Field(default=None, description="Chat last name for private chats")


class ConversationResponseReady(BaseModel):
    """Message published when a conversation response is ready to be sent.
    
    CalendarAgentSpire publishes this after processing a message.
    TelegramSpire subscribes to this and sends the response via Telegram.
    """
    chat_id: int = Field(..., description="Telegram chat ID to send the response to")
    text: str = Field(..., description="Response text to send")
    reply_markup: Optional[Any] = Field(default=None, description="Optional keyboard markup")


# ============================================================================
# Database Operation Events
# ============================================================================

class DBUserIdentifyRequest(BaseModel):
    """Request to identify and update a user in the database."""
    user_id: int = Field(..., description="Telegram user ID")
    is_bot: bool = Field(default=False, description="Whether the user is a bot")
    first_name: str = Field(..., description="User's first name")
    last_name: Optional[str] = Field(default=None, description="User's last name")
    username: Optional[str] = Field(default=None, description="User's username")
    language_code: Optional[str] = Field(default=None, description="User's language code")


class DBChatSaveRequest(BaseModel):
    """Request to save a chat to the database."""
    chat_id: int = Field(..., description="Telegram chat ID")
    chat_type: str = Field(..., description="Type of chat (private, group, etc.)")
    title: Optional[str] = Field(default=None, description="Chat title if applicable")
    username: Optional[str] = Field(default=None, description="Chat username if applicable")
    first_name: Optional[str] = Field(default=None, description="First name for private chats")
    last_name: Optional[str] = Field(default=None, description="Last name for private chats")


class DBMessageSaveRequest(BaseModel):
    """Request to save a message to the database."""
    message_id: int = Field(..., description="Telegram message ID")
    chat_id: int = Field(..., description="Chat ID where the message belongs")
    from_user_id: int = Field(..., description="User ID who sent the message")
    date: datetime = Field(..., description="When the message was sent")
    text: Optional[str] = Field(default=None, description="Message text content")
    is_bot_message: bool = Field(default=False, description="Whether this is a bot message")


class DBUserGetProfileRequest(BaseModel):
    """Request to get a user's complete profile from the database."""
    user_id: int = Field(..., description="Telegram user ID")


class DBUserUpdateTimezoneRequest(BaseModel):
    """Request to update a user's timezone preference."""
    user_id: int = Field(..., description="Telegram user ID")
    timezone: str = Field(..., description="IANA timezone identifier (e.g., 'America/New_York')")


class DBMessageProcessRequest(BaseModel):
    """Request to atomically process a message: identify user, save message, save chat, get profile.

    This consolidates 4 separate DB operations into a single atomic request to reduce
    redundant cache lookups and database queries.

    Returns: DBMessageProcessResponse with all results.
    """
    # Message fields
    message_id: int = Field(..., description="Telegram message ID")
    chat_id: int = Field(..., description="Telegram chat ID")
    user_id: int = Field(..., description="Telegram user ID who sent the message")
    text: str = Field(..., min_length=1, description="Message text content (non-empty)")
    date: datetime = Field(..., description="When the message was sent")

    # User information (for user identification)
    user_is_bot: bool = Field(default=False, description="Whether the user is a bot")
    user_first_name: str = Field(..., description="User's first name")
    user_last_name: Optional[str] = Field(default=None, description="User's last name")
    user_username: Optional[str] = Field(default=None, description="User's username")
    user_language_code: Optional[str] = Field(default=None, description="User's language code")

    # Chat information (for chat saving)
    chat_type: str = Field(..., description="Type of chat (private, group, etc.)")
    chat_title: Optional[str] = Field(default=None, description="Chat title if applicable")
    chat_username: Optional[str] = Field(default=None, description="Chat username if applicable")
    chat_first_name: Optional[str] = Field(default=None, description="Chat first name for private chats")
    chat_last_name: Optional[str] = Field(default=None, description="Chat last name for private chats")


# ============================================================================
# LLM Operation Events
# ============================================================================

class LLMConversationProcessRequest(BaseModel):
    """Request to process a conversation turn through the LLM.

    This is a lightweight message containing only the essential fields needed for LLM processing.
    It avoids sending heavy objects or sensitive credentials over the event bus.

    Design principles:
    - Only includes fields actually used by LLMSpire
    - No sensitive credentials (OAuth tokens, etc.)
    - Minimal data transfer over event bus
    - Validated at construction time
    """
    # Message fields
    message_id: int = Field(..., description="Telegram message ID")
    chat_id: int = Field(..., description="Chat ID where the message belongs")
    from_user_id: int = Field(..., description="User ID who sent the message")
    text: str = Field(..., min_length=1, description="Message text content")
    date: datetime = Field(..., description="When the message was sent")

    # User profile fields (only what's needed for LLM context)
    user_id: int = Field(..., description="User ID")
    user_first_name: str = Field(..., description="User's first name")
    user_last_name: Optional[str] = Field(default=None, description="User's last name")
    user_username: Optional[str] = Field(default=None, description="User's username")
    user_language: str = Field(default="en", description="User's preferred language")
    user_timezone: str = Field(..., description="User's timezone (IANA identifier)")
    has_google_calendar: bool = Field(..., description="Whether user has Google Calendar connected")

    # OAuth credentials for MCP tool execution (minimal, secure format)
    google_calendar_oauth_token: Optional[str] = Field(default=None, description="Serialized OAuth token for MCP (only if has_google_calendar=True)")

    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }


# ============================================================================
# Helper Functions
# ============================================================================

def telegram_message_from_aiogram(message: Any) -> TelegramMessageReceived:
    """Convert an aiogram Message object to a typed TelegramMessageReceived event.
    
    Args:
        message: aiogram.types.Message object
        
    Returns:
        TelegramMessageReceived event message
        
    Raises:
        ValueError: If required fields are missing
    """
    if not message.from_user or not message.chat or not message.text:
        raise ValueError("Message missing required fields (from_user, chat, or text)")
    
    return TelegramMessageReceived(
        message_id=message.message_id,
        chat_id=message.chat.id,
        user_id=message.from_user.id,
        text=message.text,
        date=message.date,
        user_is_bot=message.from_user.is_bot,
        user_first_name=message.from_user.first_name,
        user_last_name=message.from_user.last_name,
        user_username=message.from_user.username,
        user_language_code=message.from_user.language_code,
        chat_type=message.chat.type,
        chat_title=message.chat.title,
        chat_username=message.chat.username,
        chat_first_name=message.chat.first_name,
        chat_last_name=message.chat.last_name,
    )


def db_user_identify_from_telegram_message(msg: TelegramMessageReceived) -> DBUserIdentifyRequest:
    """Create a DBUserIdentifyRequest from a TelegramMessageReceived event.
    
    Args:
        msg: TelegramMessageReceived event
        
    Returns:
        DBUserIdentifyRequest for the event bus
    """
    return DBUserIdentifyRequest(
        user_id=msg.user_id,
        is_bot=msg.user_is_bot,
        first_name=msg.user_first_name,
        last_name=msg.user_last_name,
        username=msg.user_username,
        language_code=msg.user_language_code,
    )


def db_chat_save_from_telegram_message(msg: TelegramMessageReceived) -> DBChatSaveRequest:
    """Create a DBChatSaveRequest from a TelegramMessageReceived event.
    
    Args:
        msg: TelegramMessageReceived event
        
    Returns:
        DBChatSaveRequest for the event bus
    """
    return DBChatSaveRequest(
        chat_id=msg.chat_id,
        chat_type=msg.chat_type,
        title=msg.chat_title,
        username=msg.chat_username,
        first_name=msg.chat_first_name,
        last_name=msg.chat_last_name,
    )


def db_message_save_from_telegram_message(
    msg: TelegramMessageReceived,
    is_bot_message: bool = False
) -> DBMessageSaveRequest:
    """Create a DBMessageSaveRequest from a TelegramMessageReceived event.

    Args:
        msg: TelegramMessageReceived event
        is_bot_message: Whether this is a bot message (default: False)

    Returns:
        DBMessageSaveRequest for the event bus
    """
    return DBMessageSaveRequest(
        message_id=msg.message_id,
        chat_id=msg.chat_id,
        from_user_id=msg.user_id,
        date=msg.date,
        text=msg.text,
        is_bot_message=is_bot_message,
    )


def db_message_process_from_telegram_message(msg: TelegramMessageReceived) -> DBMessageProcessRequest:
    """Create a DBMessageProcessRequest from a TelegramMessageReceived event.

    This consolidates all the information needed for atomic message processing:
    - User identification
    - Message saving
    - Chat saving
    - Profile retrieval

    Args:
        msg: TelegramMessageReceived event

    Returns:
        DBMessageProcessRequest for the event bus
    """
    return DBMessageProcessRequest(
        message_id=msg.message_id,
        chat_id=msg.chat_id,
        user_id=msg.user_id,
        text=msg.text,
        date=msg.date,
        user_is_bot=msg.user_is_bot,
        user_first_name=msg.user_first_name,
        user_last_name=msg.user_last_name,
        user_username=msg.user_username,
        user_language_code=msg.user_language_code,
        chat_type=msg.chat_type,
        chat_title=msg.chat_title,
        chat_username=msg.chat_username,
        chat_first_name=msg.chat_first_name,
        chat_last_name=msg.chat_last_name,
    )


def llm_conversation_request_from_models(
    user_message: Any,  # TlgMessage model
    user_profile: Any   # UserProfile model
) -> LLMConversationProcessRequest:
    """Create an LLMConversationProcessRequest from TlgMessage and UserProfile models.

    This function extracts only the necessary fields from the full models to create
    a lightweight, validated event bus message. It ensures:
    - No heavy objects are sent over the event bus
    - No sensitive credentials are unnecessarily serialized
    - All required fields are validated by Pydantic

    SECURITY - OAuth Token Handling:
    - Tokens are validated and refreshed in UserService.get_user_profile() BEFORE this function
    - Only access_token is sent to MCP server (no refresh_token)
    - Refresh tokens never leave the main application
    - See GoogleCalendarCredentials.to_mcp_oauth_str() for security model details

    Args:
        user_message: TlgMessage model instance
        user_profile: UserProfile model instance (with validated, fresh OAuth tokens)

    Returns:
        LLMConversationProcessRequest for the event bus

    Example:
        >>> message = TlgMessage(message_id=123, chat_id=456, ...)
        >>> profile = UserProfile(user_id=789, ...)
        >>> request = llm_conversation_request_from_models(message, profile)
        >>> await event_bus.publish(LLM_CONVERSATION_PROCESS, request.model_dump())
    """
    # Extract OAuth token if available (in MCP-compatible format)
    # NOTE: Token is already validated and refreshed in UserService.get_user_profile()
    # Only access_token is included (no refresh_token for security)
    oauth_token = None
    if user_profile.has_google_calendar and user_profile.google_calendar_credentials:
        oauth_token = user_profile.google_calendar_credentials.to_mcp_oauth_str()

    return LLMConversationProcessRequest(
        # Message fields
        message_id=user_message.message_id,
        chat_id=user_message.chat_id,
        from_user_id=user_message.from_user_id,
        text=user_message.text,
        date=user_message.date,
        # User profile fields
        user_id=user_profile.user_id,
        user_first_name=user_profile.user.first_name,
        user_last_name=user_profile.user.last_name,
        user_username=user_profile.user.username,
        user_language=user_profile.language,
        user_timezone=user_profile.timezone,
        has_google_calendar=user_profile.has_google_calendar,
        # OAuth credentials (minimal, secure format)
        google_calendar_oauth_token=oauth_token,
    )


# ============================================================================
# Conversation History Events
# ============================================================================

class ConversationHistoryLoadRequest(BaseModel):
    """Request to load conversation history from MongoDB.

    This is used by LLMSpire to load conversation context on-demand.
    Supports pagination to load messages in chunks.
    """
    user_id: int = Field(..., description="User ID who owns the conversation")
    chat_id: int = Field(..., description="Telegram chat ID")
    limit: int = Field(default=20, ge=1, le=100, description="Maximum number of messages to load")
    offset: int = Field(default=0, ge=0, description="Number of messages to skip (for pagination)")

    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }


class ConversationHistoryLoadResponse(BaseModel):
    """Response containing loaded conversation history.

    Returns messages in chronological order (oldest first).
    """
    messages: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of conversation messages in Gemini format"
    )
    total_count: int = Field(..., description="Total number of messages available")
    has_more: bool = Field(..., description="Whether there are more messages to load")

    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }


class ConversationHistorySaveRequest(BaseModel):
    """Request to save a conversation message to MongoDB.

    This is used by LLMSpire to persist conversation messages after each turn.
    """
    user_id: int = Field(..., description="User ID who owns the conversation")
    chat_id: int = Field(..., description="Telegram chat ID")
    role: str = Field(..., description="Message role: 'user' or 'assistant'")
    content: str = Field(..., description="Message text content")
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


class ConversationSummaryCreateRequest(BaseModel):
    """Request to create a summary of old conversation messages.

    This is used when conversation history grows too large.
    The summary is created by the LLM and stored in MongoDB.
    """
    user_id: int = Field(..., description="User ID who owns the conversation")
    chat_id: int = Field(..., description="Telegram chat ID")
    message_count: int = Field(..., ge=1, description="Number of old messages to summarize")

    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }

