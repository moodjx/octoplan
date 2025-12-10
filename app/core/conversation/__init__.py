"""
Conversation domain module for persistent conversation storage.

This module provides models and utilities for storing and retrieving
conversation messages from MongoDB.
"""

from .conversation_message_model import ConversationMessage, ConversationSummary

__all__ = [
    "ConversationMessage",
    "ConversationSummary",
]

