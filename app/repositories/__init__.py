"""
Spire Modules - Repositories

I/O-related repository modules used by Spires.
These handle database operations and caching.

Note: Thin repositories (ChatRepository, PreferencesRepository) have been removed.
Simple CRUD operations are now handled directly in DBSpire event handlers.
Only complex repositories with caching or OAuth logic remain.
"""

from .user_repository import UserRepository, UserRepositoryProtocol
from .message_repository import MessageRepository, MessageRepositoryProtocol
from .google_calendar_repository import GoogleCalendarCredentialsRepository, GoogleCalendarCredentialsRepositoryProtocol

__all__ = [
    "UserRepository",
    "UserRepositoryProtocol",
    "MessageRepository",
    "MessageRepositoryProtocol",
    "GoogleCalendarCredentialsRepository",
    "GoogleCalendarCredentialsRepositoryProtocol",
]
