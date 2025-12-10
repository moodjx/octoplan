"""
Cache service implementing Write-Through Cache pattern with MongoDB as primary store

Uses Memcached as the caching backend.
"""

from app.utils.logger import get_logger
import json
from typing import Optional, Any, List, Protocol, Union

logger = get_logger(__name__)


class CacheBackend(Protocol):
    """Protocol for cache backend implementations (Memcached)"""

    async def get(self, key: str) -> Optional[str]:
        """Get a value from cache"""
        ...

    async def set(self, key: str, value: Union[str, int, float], ex: Optional[int] = None) -> bool:
        """Set a value in cache with optional expiration"""
        ...

    async def delete(self, key: str) -> bool:
        """Delete a key from cache"""
        ...

    async def exists(self, key: str) -> bool:
        """Check if a key exists in cache"""
        ...


class CacheService:
    """
    Cache service implementing Write-Through Cache pattern

    Architecture:
    - MongoDB: Primary data store (source of truth)
    - Memcached: Read-only cache for performance optimization
    - Write Pattern: Write-Through - write to MongoDB first, then update cache
    - Read Pattern: Cache-Aside - check cache first, fallback to MongoDB on cache miss

    Uses Memcached backend via CacheBackend protocol.
    """

    def __init__(self, cache_backend: CacheBackend):
        """
        Initialize CacheService with a cache backend.

        Args:
            cache_backend: MemcachedManager (implements CacheBackend protocol)
        """
        self.cache_backend = cache_backend
        
        # Cache TTL settings (in seconds)
        self.DEFAULT_TTL = 3600  # 1 hour
        self.MESSAGE_TTL = 7200  # 2 hours for messages
        self.USER_TTL = 86400    # 24 hours for user data
        self.USER_PROFILE_TTL = 86400  # 24 hours for user profiles (comprehensive data)
        self.CHAT_TTL = 43200    # 12 hours for chat data
    
    def _get_message_key(self, message_id: int, chat_id: int) -> str:
        """Generate cache key for message"""
        return f"message:{chat_id}:{message_id}"
    
    def _get_user_key(self, user_id: int) -> str:
        """Generate cache key for user"""
        return f"user:{user_id}"

    def _get_user_profile_key(self, user_id: int) -> str:
        """Generate cache key for user profile"""
        return f"user_profile:{user_id}"
    
    def _get_chat_key(self, chat_id: int) -> str:
        """Generate cache key for chat"""
        return f"chat:{chat_id}"
    
    def _get_chat_messages_key(self, chat_id: int) -> str:
        """Generate cache key for chat messages list"""
        return f"chat_messages:{chat_id}"
    
    def _serialize_model(self, model: Any) -> str:
        """Serialize a Pydantic model to JSON string"""
        try:
            return model.model_dump_json()
        except Exception as e:
            logger.error(f"Failed to serialize model: {e}")
            return "{}"
    

    async def cache_message(self, message: Any) -> bool:
        """
        Cache a message (called after successful MongoDB write)
        """
        try:
            key = self._get_message_key(message.message_id, message.chat_id)
            data = self._serialize_model(message)

            success = await self.cache_backend.set(key, data, ex=self.MESSAGE_TTL)
            if success:
                logger.debug(f"Cached message {message.message_id} in chat {message.chat_id}")

                # Also update the chat messages list cache
                await self._update_chat_messages_cache(message.chat_id, message)

            return success
        except Exception as e:
            logger.error(f"Failed to cache message: {e}")
            return False

    async def get_cached_message(self, message_id: int, chat_id: int) -> Optional[Any]:
        """
        Get a cached message
        """
        try:
            key = self._get_message_key(message_id, chat_id)
            data = await self.cache_backend.get(key)

            if data:
                logger.debug(f"Cache hit for message {message_id} in chat {chat_id}")
                return data  # Return raw data, let the caller deserialize

            logger.debug(f"Cache miss for message {message_id} in chat {chat_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to get cached message: {e}")
            return None

    async def cache_user(self, user: Any) -> bool:
        """
        Cache a user (called after successful MongoDB write)
        """
        try:
            key = self._get_user_key(user.id)
            data = self._serialize_model(user)

            success = await self.cache_backend.set(key, data, ex=self.USER_TTL)
            if success:
                logger.debug(f"Cached user {user.id}")

            return success
        except Exception as e:
            logger.error(f"Failed to cache user: {e}")
            return False

    async def get_cached_user(self, user_id: int) -> Optional[Any]:
        """
        Get a cached user
        """
        try:
            key = self._get_user_key(user_id)
            data = await self.cache_backend.get(key)

            if data:
                logger.debug(f"Cache hit for user {user_id}")
                return data  # Return raw data, let the caller deserialize

            logger.debug(f"Cache miss for user {user_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to get cached user: {e}")
            return None

    async def cache_user_profile(self, user_profile: Any) -> bool:
        """
        Cache a complete user profile (called after successful MongoDB operations)

        This caches the comprehensive UserProfile object that includes:
        - User basic information
        - User preferences
        - Google Calendar credentials
        """
        try:
            key = self._get_user_profile_key(user_profile.user_id)
            data = self._serialize_model(user_profile)

            success = await self.cache_backend.set(key, data, ex=self.USER_PROFILE_TTL)
            if success:
                logger.debug(f"Cached user profile {user_profile.user_id}")

            return success
        except Exception as e:
            logger.error(f"Failed to cache user profile: {e}")
            return False

    async def get_cached_user_profile(self, user_id: int) -> Optional[Any]:
        """
        Get a cached user profile
        """
        try:
            key = self._get_user_profile_key(user_id)
            data = await self.cache_backend.get(key)

            if data:
                logger.debug(f"Cache hit for user profile {user_id}")
                return data  # Return raw data, let the caller deserialize

            logger.debug(f"Cache miss for user profile {user_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to get cached user profile: {e}")
            return None

    async def cache_chat(self, chat: Any) -> bool:
        """
        Cache a chat (called after successful MongoDB write)
        """
        try:
            key = self._get_chat_key(chat.id)
            data = self._serialize_model(chat)

            success = await self.cache_backend.set(key, data, ex=self.CHAT_TTL)
            if success:
                logger.debug(f"Cached chat {chat.id}")

            return success
        except Exception as e:
            logger.error(f"Failed to cache chat: {e}")
            return False

    async def get_cached_chat(self, chat_id: int) -> Optional[Any]:
        """
        Get a cached chat
        """
        try:
            key = self._get_chat_key(chat_id)
            data = await self.cache_backend.get(key)

            if data:
                logger.debug(f"Cache hit for chat {chat_id}")
                return data  # Return raw data, let the caller deserialize

            logger.debug(f"Cache miss for chat {chat_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to get cached chat: {e}")
            return None
    
    async def _update_chat_messages_cache(self, chat_id: int, new_message: Any) -> bool:
        """
        Update the cached list of recent messages for a chat
        """
        try:
            key = self._get_chat_messages_key(chat_id)
            
            # Get existing cached messages
            cached_data = await self.cache_backend.get(key)
            messages = []

            if cached_data:
                try:
                    messages_data = json.loads(cached_data)
                    # Skip deserialization, work with raw data
                    messages = [msg for msg in messages_data if msg]
                    # messages are already filtered above
                except Exception as e:
                    logger.warning(f"Failed to parse cached messages for chat {chat_id}: {e}")
                    messages = []

            # Add new message and keep only the most recent 50
            # Convert new_message to dict if it's a model
            if hasattr(new_message, 'model_dump_json'):
                new_message_data = json.loads(new_message.model_dump_json())
            else:
                new_message_data = new_message

            messages.append(new_message_data)
            messages = sorted(messages, key=lambda m: m.get('date', 0), reverse=True)[:50]

            # Serialize and cache
            messages_data = messages
            serialized = json.dumps(messages_data)

            return await self.cache_backend.set(key, serialized, ex=self.MESSAGE_TTL)
            
        except Exception as e:
            logger.error(f"Failed to update chat messages cache: {e}")
            return False
    
    async def get_cached_chat_messages(self, chat_id: int, limit: int = 10) -> List[Any]:
        """
        Get cached recent messages for a chat
        """
        try:
            key = self._get_chat_messages_key(chat_id)
            cached_data = await self.cache_backend.get(key)
            
            if not cached_data:
                logger.debug(f"Cache miss for chat messages {chat_id}")
                return []
            
            messages_data = json.loads(cached_data)
            messages = []
            
            for msg_data in messages_data[:limit]:
                if msg_data:
                    messages.append(msg_data)  # Return raw data
            
            logger.debug(f"Cache hit for chat messages {chat_id}, returned {len(messages)} messages")
            return messages
            
        except Exception as e:
            logger.error(f"Failed to get cached chat messages: {e}")
            return []
    
    async def invalidate_user_cache(self, user_id: int) -> bool:
        """
        Invalidate all cached user-related data

        This method ensures consistency by invalidating:
        - Individual user cache
        - User profile cache (which aggregates user + preferences + oauth)

        Should be called whenever ANY user-related data changes.
        """
        try:
            user_key = self._get_user_key(user_id)
            profile_key = self._get_user_profile_key(user_id)

            # Delete both user and user profile cache
            user_deleted = await self.cache_backend.delete(user_key)
            profile_deleted = await self.cache_backend.delete(profile_key)

            logger.debug(f"Invalidated user cache for user {user_id} (user: {user_deleted}, profile: {profile_deleted})")
            return user_deleted or profile_deleted
        except Exception as e:
            logger.error(f"Failed to invalidate user cache: {e}")
            return False

    async def invalidate_chat_cache(self, chat_id: int) -> bool:
        """
        Invalidate cached chat data
        """
        try:
            chat_key = self._get_chat_key(chat_id)
            messages_key = self._get_chat_messages_key(chat_id)

            # Delete both chat and messages cache
            chat_deleted = await self.cache_backend.delete(chat_key)
            messages_deleted = await self.cache_backend.delete(messages_key)
            
            return chat_deleted or messages_deleted
        except Exception as e:
            logger.error(f"Failed to invalidate chat cache: {e}")
            return False
