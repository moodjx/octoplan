"""
Message repository implementation
"""

from typing import Optional, List, Protocol, runtime_checkable

from app.core.message.message_model import TlgMessage
from app.spire_modules.connections.mongodb.base_repository import BaseRepository
from app.spire_modules.connections.mongodb.connection import DatabaseManager
from app.spire_modules.cache import CacheServiceProtocol
from app.utils.retry import critical_db_retry
from app.utils.logger import get_logger, LogContext

logger = get_logger(__name__)


@runtime_checkable
class MessageRepositoryProtocol(Protocol):
    """Protocol for message repository operations"""

    async def find_by_message_and_chat_id(self, message_id: int, chat_id: int) -> Optional[TlgMessage]:
        """Find a message by its Telegram message ID and chat ID"""
        ...

    async def find_by_chat_id(self, chat_id: int, limit: Optional[int] = None) -> List[TlgMessage]:
        """Find recent messages in a chat"""
        ...

    async def find_by_user_id(self, user_id: int, limit: Optional[int] = None) -> List[TlgMessage]:
        """Find recent messages by a user"""
        ...

    async def create_message(self, message: TlgMessage) -> TlgMessage:
        """Create a new message"""
        ...


class MessageRepository(BaseRepository[TlgMessage], MessageRepositoryProtocol):
    """
    Repository for TlgMessage operations with Cache-Aside pattern
    """

    def __init__(self, database_manager: DatabaseManager, cache_service: Optional[CacheServiceProtocol] = None):
        super().__init__("messages", TlgMessage, database_manager)
        self.cache_service = cache_service
    
    async def find_by_message_and_chat_id(self, message_id: int, chat_id: int) -> Optional[TlgMessage]:
        """
        Find a message by message ID and chat ID using Cache-Aside pattern
        """
        # Step 1: Check cache first
        if self.cache_service:
            try:
                cached_data = await self.cache_service.get_cached_message(message_id, chat_id)
                if cached_data:
                    # Deserialize the cached data
                    if isinstance(cached_data, str):
                        cached_message = TlgMessage.model_validate_json(cached_data)
                    else:
                        cached_message = cached_data
                    logger.cache_operation("get", f"message:{chat_id}:{message_id}", hit=True)
                    return cached_message
            except Exception as e:
                logger.warning_operation("cache read", f"failed for message {message_id}", LogContext.CACHE, {"error": str(e)})

        # Step 2: Cache miss - read from MongoDB
        message = await self.find_one({"message_id": message_id, "chat_id": chat_id})

        # Step 3: Populate cache (best effort)
        if self.cache_service and message:
            try:
                await self.cache_service.cache_message(message)
                logger.cache_operation("set", f"message:{chat_id}:{message_id}", details={"source": "database_read"})
            except Exception as e:
                logger.warning_operation("cache write", f"failed for message {message_id}", LogContext.CACHE, {"error": str(e)})

        return message
    
    async def find_by_chat_id(self, chat_id: int, limit: Optional[int] = None) -> List[TlgMessage]:
        """
        Find messages by chat ID, ordered by date (newest first) using Cache-Aside pattern
        Optimized with compound index and batch caching
        """
        # Step 1: Check cache first (for recent messages)
        if self.cache_service and limit and limit <= 50:  # Only use cache for small queries
            try:
                cached_messages = await self.cache_service.get_cached_chat_messages(chat_id, limit)
                if cached_messages:
                    # Convert cached entries to TlgMessage models
                    results: List[TlgMessage] = []
                    for item in cached_messages:
                        if isinstance(item, str):
                            results.append(TlgMessage.model_validate_json(item))
                        elif isinstance(item, dict):
                            results.append(TlgMessage(**item))
                        else:
                            results.append(item)  # assume already a TlgMessage
                    logger.debug(f"Cache hit for chat {chat_id} messages, returned {len(results)} messages")
                    return results
            except Exception as e:
                logger.warning(f"Cache read failed for chat {chat_id}: {e}")

        # Step 2: Cache miss - read from MongoDB with optimized query
        try:
            # Use compound index (chat_id, date) for optimal performance
            cursor = self.collection.find(
                {"chat_id": chat_id},
                # Exclude large fields if not needed for basic queries
                {"_id": 0}  # Exclude MongoDB _id field
            ).sort("date", -1)

            if limit:
                cursor = cursor.limit(limit)

            documents = await cursor.to_list(length=limit)
            results = [self.model_class(**document) for document in documents]

            logger.debug(f"Database read for chat {chat_id} messages, returned {len(results)} messages")

            # Step 3: Batch cache population (more efficient than individual caching)
            if self.cache_service and results and limit and limit <= 50:
                try:
                    await self._batch_cache_messages(results)
                except Exception as e:
                    logger.warning(f"Failed to populate cache for chat {chat_id}: {e}")

            return results
        except Exception as e:
            logger.error(f"Error finding messages by chat_id in {self.collection_name}: {e}", exc_info=True)
            raise
    
    async def find_by_user_id(self, user_id: int, limit: Optional[int] = None) -> List[TlgMessage]:
        """
        Find messages by user ID, ordered by date (newest first)
        """
        try:
            cursor = self.collection.find({"from_user_id": user_id}).sort("date", -1)
            if limit:
                cursor = cursor.limit(limit)
            
            documents = await cursor.to_list(length=limit)
            results = []
            for document in documents:
                # Remove MongoDB's _id field before creating model
                document.pop("_id", None)
                results.append(self.model_class(**document))
            
            return results
        except Exception as e:
            logger.error(f"Error finding messages by user_id in {self.collection_name}: {e}", exc_info=True)
            raise

    async def _batch_cache_messages(self, messages: List[TlgMessage]) -> None:
        """
        Efficiently cache multiple messages in batch

        Args:
            messages: List of messages to cache
        """
        if not self.cache_service:
            return

        try:
            # Cache messages individually but in a batch operation
            for message in messages:
                await self.cache_service.cache_message(message)
            logger.debug(f"Batch cached {len(messages)} messages")
        except Exception as e:
            logger.warning(f"Batch cache operation failed: {e}")
            # Don't raise - caching is best effort
    
    @critical_db_retry
    async def create_message(self, message: TlgMessage) -> TlgMessage:
        """
        Create a new message with critical retry logic
        Message creation is essential for the application flow
        """
        await self.create(message)
        logger.info(f"Created message {message.message_id} in chat {message.chat_id}")
        return message
