"""
User repository implementation
"""

from typing import Optional, Protocol, runtime_checkable

from app.core.user.user_model import TlgUser
from app.spire_modules.connections.mongodb.base_repository import BaseRepository
from app.spire_modules.connections.mongodb.connection import DatabaseManager
from app.spire_modules.cache import CacheService
from app.utils.retry import critical_db_retry
from app.utils.logger import get_logger, LogContext

logger = get_logger(__name__)


@runtime_checkable
class UserRepositoryProtocol(Protocol):
    """Protocol for user repository operations"""

    async def find_by_telegram_id(self, telegram_id: int) -> Optional[TlgUser]:
        """Find a user by their Telegram ID"""
        ...


    async def create_or_update_user(self, user: TlgUser) -> TlgUser:
        """Create a new user or update existing one"""
        ...


class UserRepository(BaseRepository[TlgUser], UserRepositoryProtocol):
    """
    Repository for TlgUser operations with Cache-Aside pattern
    """

    def __init__(self, database_manager: DatabaseManager, cache_service: Optional[CacheService] = None):
        super().__init__("users", TlgUser, database_manager)
        self.cache_service = cache_service
    
    async def find_by_telegram_id(self, telegram_id: int) -> Optional[TlgUser]:
        """
        Find a user by their Telegram ID using Cache-Aside pattern
        """
        # Step 1: Check cache first
        if self.cache_service:
            try:
                cached_data = await self.cache_service.get_cached_user(telegram_id)
                if cached_data:
                    # Deserialize the cached data
                    if isinstance(cached_data, str):
                        cached_user = TlgUser.model_validate_json(cached_data)
                    else:
                        cached_user = cached_data
                    logger.cache_operation("get", f"user:{telegram_id}", hit=True)
                    return cached_user
            except Exception as e:
                logger.warning_operation("cache read", f"failed for user {telegram_id}", LogContext.CACHE, {"error": str(e)})

        # Step 2: Cache miss - read from MongoDB with projection
        user = await self.find_one({"id": telegram_id})

        # Step 3: Populate cache (best effort)
        if self.cache_service and user:
            try:
                await self.cache_service.cache_user(user)
                logger.debug(f"Cached user {telegram_id} after database read")
            except Exception as e:
                logger.warning(f"Failed to cache user {telegram_id}: {e}")

        return user
    
    @critical_db_retry
    async def create_or_update_user(self, user: TlgUser) -> TlgUser:
        """
        Create a new user or update existing one with Write-Through Cache pattern
        Uses critical retry logic since user creation is essential for the application
        """
        existing_user = await self.find_by_telegram_id(user.id)
        if existing_user:
            # Update existing user in MongoDB
            update_data = user.model_dump(exclude_unset=True)
            await self.update_one({"id": user.id}, update_data)
            logger.info(f"Updated user {user.id}")

            # Invalidate cache to ensure consistency (since UserProfile aggregates multiple data sources)
            if self.cache_service:
                try:
                    await self.cache_service.invalidate_user_cache(user.id)
                    logger.debug(f"Invalidated user cache for user {user.id} after update")
                except Exception as e:
                    logger.warning(f"Failed to invalidate user cache for user {user.id}: {e}")

            return user
        else:
            # Create new user in MongoDB
            await self.create(user)
            logger.info(f"Created new user {user.id}")

            # Note: No need to cache new user since UserProfile will be loaded on first access
            # This avoids potential consistency issues with partial data caching

            return user


