"""
Google Calendar credentials repository implementation
"""

from app.utils.logger import get_logger
from typing import Optional, Protocol, runtime_checkable
from datetime import datetime, timezone

from app.core.oauth.google_calendar_model import GoogleCalendarCredentials
from app.spire_modules.connections.mongodb.base_repository import BaseRepository
from app.spire_modules.connections.mongodb.connection import DatabaseManager
from app.spire_modules.cache import CacheService

logger = get_logger(__name__)


@runtime_checkable
class GoogleCalendarCredentialsRepositoryProtocol(Protocol):
    """
    Protocol for Google Calendar credentials repository implementations

    IMPORTANT: This repository should ONLY be used by GoogleCalendarOAuthService.
    Direct access bypasses token validation and refresh logic.
    All external callers should use GoogleCalendarOAuthService.get_user_credentials() instead.
    """

    def set_client_credentials(self, client_id: str, client_secret: str) -> None:
        """Set OAuth client credentials for model reconstruction"""
        ...

    async def _find_by_user_id(self, user_id: int) -> Optional[GoogleCalendarCredentials]:
        """
        INTERNAL: Find credentials by user ID without validation

        WARNING: This method does NOT validate or refresh tokens.
        Only use this from GoogleCalendarOAuthService.
        External callers should use GoogleCalendarOAuthService.get_user_credentials() instead.
        """
        ...

    async def create_or_update_credentials(self, credentials: GoogleCalendarCredentials) -> GoogleCalendarCredentials:
        """Create new credentials or update existing ones"""
        ...

    async def deactivate_credentials(self, user_id: int) -> bool:
        """Deactivate credentials for a user"""
        ...

    async def update_last_used(self, user_id: int) -> bool:
        """Update last used timestamp for credentials"""
        ...

    async def update_tokens(self, user_id: int, access_token: str, refresh_token: str, expiry: Optional[datetime] = None) -> bool:
        """Update OAuth tokens for a user"""
        ...


class GoogleCalendarCredentialsRepository(BaseRepository[GoogleCalendarCredentials]):
    """
    MongoDB repository for Google Calendar OAuth credentials

    SECURITY NOTE: This repository handles sensitive OAuth credentials.
    All operations should be logged for security auditing.
    """

    def __init__(self, database_manager: DatabaseManager, client_id: Optional[str] = None, client_secret: Optional[str] = None, cache_service: Optional[CacheService] = None):
        super().__init__(
            collection_name="google_calendar_credentials",
            model_class=GoogleCalendarCredentials,
            database_manager=database_manager
        )
        # Store client credentials for model reconstruction (not stored in DB)
        self._client_id = client_id
        self._client_secret = client_secret
        self.cache_service = cache_service

    def set_client_credentials(self, client_id: str, client_secret: str):
        """Set OAuth client credentials for model reconstruction"""
        self._client_id = client_id
        self._client_secret = client_secret

    async def _find_by_user_id(self, user_id: int) -> Optional[GoogleCalendarCredentials]:
        """
        INTERNAL: Find active Google Calendar credentials by user ID without validation

        WARNING: This method does NOT validate or refresh tokens.
        Only use this from GoogleCalendarOAuthService.
        External callers should use GoogleCalendarOAuthService.get_user_credentials() instead.

        Args:
            user_id: Telegram user ID

        Returns:
            GoogleCalendarCredentials if found and active, None otherwise
        """
        try:
            # Ensure client credentials are available from environment config
            if not self._client_id or not self._client_secret:
                raise ValueError("Client credentials not set in repository. Call set_client_credentials() first.")

            # Use custom find method to handle SecretStr reconstruction
            document = await self.collection.find_one({
                "user_id": user_id,
                "is_active": True
            })

            if document:
                logger.debug(f"Found Google Calendar credentials for user {user_id}")
                # Remove MongoDB's _id field and reconstruct model
                document.pop("_id", None)

                # Reconstruct model from database document (client credentials handled separately)
                credentials = GoogleCalendarCredentials.from_mongo_dict(document)

                # Note: last_used timestamp is updated separately when credentials are actually used
                # (e.g., during token validation in CalendarAPISpire), not during profile loading
                return credentials
            else:
                logger.debug(f"No active Google Calendar credentials found for user {user_id}")
                return None

        except Exception as e:
            logger.error(f"Error finding Google Calendar credentials for user {user_id}: {e}", exc_info=True)
            raise

    async def create_or_update_credentials(self, credentials: GoogleCalendarCredentials) -> GoogleCalendarCredentials:
        """
        Create new credentials or update existing ones

        Args:
            credentials: GoogleCalendarCredentials to save

        Returns:
            Saved GoogleCalendarCredentials
        """
        try:
            # Check if credentials already exist for this user
            existing_doc = await self.collection.find_one({
                "user_id": credentials.user_id,
                "is_active": True
            })

            if existing_doc:
                # Update existing credentials using MongoDB-safe data
                update_data = credentials.to_mongo_dict()
                update_data["updated_at"] = datetime.now(timezone.utc)

                await self.collection.update_one(
                    {"user_id": credentials.user_id, "is_active": True},
                    {"$set": update_data}
                )
                logger.info(f"Updated Google Calendar credentials for user {credentials.user_id}")
            else:
                # Create new credentials using MongoDB-safe data
                document = credentials.to_mongo_dict()
                await self.collection.insert_one(document)
                logger.info(f"Created new Google Calendar credentials for user {credentials.user_id}")

            return credentials
            
        except Exception as e:
            logger.error(f"Error saving Google Calendar credentials for user {credentials.user_id}: {e}", exc_info=True)
            raise

    async def deactivate_credentials(self, user_id: int) -> bool:
        """
        Deactivate Google Calendar credentials for a user
        
        Args:
            user_id: Telegram user ID
            
        Returns:
            True if credentials were deactivated, False if none found
        """
        try:
            result = await self.update_one(
                {"user_id": user_id, "is_active": True},
                {
                    "is_active": False,
                    "updated_at": datetime.now(timezone.utc)
                }
            )
            
            if result:
                logger.info(f"Deactivated Google Calendar credentials for user {user_id}")
                return True
            else:
                logger.debug(f"No active Google Calendar credentials to deactivate for user {user_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error deactivating Google Calendar credentials for user {user_id}: {e}", exc_info=True)
            raise

    async def update_last_used(self, user_id: int) -> bool:
        """
        Update last used timestamp for credentials
        
        Args:
            user_id: Telegram user ID
            
        Returns:
            True if updated successfully, False if no credentials found
        """
        try:
            result = await self.update_one(
                {"user_id": user_id, "is_active": True},
                {"last_used": datetime.now(timezone.utc)}
            )
            
            if result:
                logger.debug(f"Updated last used timestamp for user {user_id} Google Calendar credentials")
                return True
            else:
                logger.debug(f"No active Google Calendar credentials found to update for user {user_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error updating last used timestamp for user {user_id}: {e}", exc_info=True)
            raise

    async def update_tokens(self, user_id: int, access_token: str, refresh_token: str, expiry: Optional[datetime] = None) -> bool:
        """
        Update OAuth tokens for a user
        
        Args:
            user_id: Telegram user ID
            access_token: New access token
            refresh_token: New refresh token
            expiry: Token expiry time
            
        Returns:
            True if updated successfully, False if no credentials found
        """
        try:
            # Store tokens as plain strings for MongoDB
            update_data = {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "updated_at": datetime.now(timezone.utc),
                "last_used": datetime.now(timezone.utc)
            }

            if expiry:
                update_data["expiry"] = expiry

            result = await self.collection.update_one(
                {"user_id": user_id, "is_active": True},
                {"$set": update_data}
            )

            if result.modified_count > 0:
                logger.info(f"Updated OAuth tokens for user {user_id}")

                # Invalidate user profile cache since OAuth credentials changed
                if self.cache_service:
                    try:
                        await self.cache_service.invalidate_user_cache(user_id)
                        logger.debug(f"Invalidated user profile cache for user {user_id} after OAuth token update")
                    except Exception as e:
                        logger.warning(f"Failed to invalidate user profile cache for user {user_id}: {e}")

                return True
            else:
                logger.warning(f"No active Google Calendar credentials found to update tokens for user {user_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error updating OAuth tokens for user {user_id}: {e}", exc_info=True)
            raise
