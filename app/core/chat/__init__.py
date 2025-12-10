"""
Chat domain

NOTE: ChatRepository has been removed - chat operations are now handled directly in DBSpire.
"""

from .chat_model import TlgChat

__all__ = [
    "TlgChat",
]
