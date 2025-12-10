"""Common event topics and type aliases for Spire EventBus.

Per design, topics are strings; messages can be any Python object (dict/str/objects).

IMPORTANT: For type safety and clear contracts, prefer using typed message models
from app.spire.event_messages instead of raw dictionaries or external objects.
"""
from __future__ import annotations

from typing import Any, Callable, Awaitable

Message = Any
Handler = Callable[[str, Message], Awaitable[Any]]

# Re-export typed event message models for convenience
from app.spire.event_messages import (
    TelegramMessageReceived,
    ConversationResponseReady,
    DBUserIdentifyRequest,
    DBChatSaveRequest,
    DBMessageSaveRequest,
    DBUserGetProfileRequest,
    DBUserUpdateTimezoneRequest,
    DBMessageProcessRequest,
    LLMConversationProcessRequest,
    ConversationHistoryLoadRequest,
    ConversationHistoryLoadResponse,
    ConversationHistorySaveRequest,
    ConversationSummaryCreateRequest,
    telegram_message_from_aiogram,
    db_user_identify_from_telegram_message,
    db_chat_save_from_telegram_message,
    db_message_save_from_telegram_message,
    db_message_process_from_telegram_message,
    llm_conversation_request_from_models,
)


# Core topics (expand as needed)
TELEGRAM_MESSAGE_RECEIVED = "telegram.message.received"
CONVERSATION_RESPONSE_READY = "conversation.response.ready"

# DB topics - DBSpire is the sole owner of DB operations
# Request/Reply pattern: publish request, subscribe to reply with request_id
DB_USER_GET_PROFILE = "db.user.get_profile"
DB_USER_GET_PROFILE_REPLY = "db.user.get_profile.reply"
DB_USER_IDENTIFY_AND_UPDATE = "db.user.identify_and_update"
DB_USER_IDENTIFY_AND_UPDATE_REPLY = "db.user.identify_and_update.reply"
DB_MESSAGE_SAVE = "db.message.save"
DB_MESSAGE_SAVE_REPLY = "db.message.save.reply"
DB_CHAT_SAVE = "db.chat.save"
DB_CHAT_SAVE_REPLY = "db.chat.save.reply"
DB_PERSIST_CHAT = "db.persist.chat"  # Legacy event, kept for compatibility
DB_MESSAGE_PROCESS = "db.message.process"  # Atomic message processing: identify user, save message, save chat, get profile
DB_MESSAGE_PROCESS_REPLY = "db.message.process.reply"

# User preferences events
DB_USER_UPDATE_TIMEZONE = "db.user.update_timezone"
DB_USER_NEEDS_CALENDAR_SETUP = "db.user.needs_calendar_setup"

# OAuth topics - CalendarAPISpire is the sole owner of OAuth operations
OAUTH_START = "oauth.start"
OAUTH_CALLBACK = "oauth.callback"
OAUTH_VALIDATE_TOKEN = "oauth.validate_token"  # Request token validation and refresh if needed
OAUTH_INITIATE = "oauth.initiate"  # Initiate OAuth flow for user
OAUTH_REVOKE = "oauth.revoke"  # Revoke user's OAuth access

# Calendar topics
CALENDAR_EVENT_CREATE = "calendar.event.create"
CALENDAR_EVENT_UPDATE = "calendar.event.update"
CALENDAR_EVENT_DELETE = "calendar.event.delete"

# LLM topics
LLM_CONVERSATION_PROCESS = "llm.conversation.process"

# Conversation history topics - DBSpire owns conversation message storage
CONVERSATION_HISTORY_LOAD = "conversation.history.load"  # Load conversation messages
CONVERSATION_HISTORY_LOAD_REPLY = "conversation.history.load.reply"
CONVERSATION_HISTORY_SAVE = "conversation.history.save"  # Save conversation message
CONVERSATION_HISTORY_SAVE_REPLY = "conversation.history.save.reply"
CONVERSATION_SUMMARY_CREATE = "conversation.summary.create"  # Create summary of old messages
CONVERSATION_SUMMARY_CREATE_REPLY = "conversation.summary.create.reply"
