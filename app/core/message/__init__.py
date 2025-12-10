"""
Message domain

NOTE: Repository has been moved to app-level modules
Import MessageRepository from app.repositories.message_repository

MessageService has been removed - message operations are now handled directly in DBSpire.
"""

from .message_model import TlgMessage

__all__ = [
    "TlgMessage",
]
