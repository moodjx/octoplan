"""
Spire Modules - Services

I/O-related service modules used by Spires.
These handle external API calls, database operations, and LLM interactions.

Note: MessageService has been removed - message operations are now handled directly in DBSpire.
UserService is kept for complex operations like timezone management and OAuth integration.
"""

from .user_service import UserService
from .google_calendar_service import GoogleCalendarOAuthService, GoogleCalendarOAuthServiceProtocol
from .chat_service import ChatService
from .llm_service import LLMService
from .tool_service import ToolService
from .conversation_machine import ConversationMachine

__all__ = [
    "UserService",
    "GoogleCalendarOAuthService",
    "GoogleCalendarOAuthServiceProtocol",
    "ChatService",
    "LLMService",
    "ToolService",
    "ConversationMachine",
]
