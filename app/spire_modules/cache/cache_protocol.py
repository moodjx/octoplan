"""
Cache service protocol for dependency injection
"""

from typing import Optional, List, Protocol, TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.message.message_model import TlgMessage
    from app.core.user.user_model import TlgUser
    from app.core.user.user_profile_model import UserProfile
    from app.core.chat.chat_model import TlgChat


class CacheServiceProtocol(Protocol):
    """
    Protocol for cache service operations
    
    This protocol defines the interface for cache operations without
    creating circular dependencies with domain models.
    """
    
    async def cache_message(self, message: "TlgMessage") -> bool:
        """Cache a message (called after successful MongoDB write)"""
        ...
    
    async def get_cached_message(self, message_id: int, chat_id: int) -> Optional["TlgMessage"]:
        """Get a cached message"""
        ...
    
    async def cache_user(self, user: "TlgUser") -> bool:
        """Cache a user (called after successful MongoDB write)"""
        ...
    
    async def get_cached_user(self, user_id: int) -> Optional["TlgUser"]:
        """Get a cached user"""
        ...
    
    async def cache_user_profile(self, user_profile: "UserProfile") -> bool:
        """Cache a complete user profile (called after successful MongoDB operations)"""
        ...
    
    async def get_cached_user_profile(self, user_id: int) -> Optional["UserProfile"]:
        """Get a cached user profile"""
        ...
    
    async def cache_chat(self, chat: "TlgChat") -> bool:
        """Cache a chat (called after successful MongoDB write)"""
        ...
    
    async def get_cached_chat(self, chat_id: int) -> Optional["TlgChat"]:
        """Get a cached chat"""
        ...
    
    async def get_cached_chat_messages(self, chat_id: int, limit: int = 10) -> List["TlgMessage"]:
        """Get cached recent messages for a chat"""
        ...
    
    async def invalidate_user_cache(self, user_id: int) -> bool:
        """Invalidate all cached user-related data"""
        ...
    
    async def invalidate_chat_cache(self, chat_id: int) -> bool:
        """Invalidate cached chat data"""
        ...
