"""
User service for handling user identification, creation, updates, and timezone management
"""

from app.utils.logger import get_logger
from datetime import datetime, timezone as dt_timezone
from typing import Optional
from aiogram.types import User as AiogramUser

from app.core.user.user_model import TlgUser
from app.core.user.user_profile_model import UserProfile
from app.core.preferences.preferences_model import UserPreferences
from app.repositories.user_repository import UserRepositoryProtocol
from app.services.google_calendar_service import GoogleCalendarOAuthServiceProtocol
from app.spire_modules.cache import CacheService
from app.spire_modules.connections.mongodb.connection import DatabaseManager

logger = get_logger(__name__)


class UserService:
    """
    Service for managing users, their identification, timezone settings, and OAuth integration
    """

    def __init__(
        self,
        user_repo: UserRepositoryProtocol,
        db_manager: DatabaseManager,
        google_calendar_oauth_service: Optional[GoogleCalendarOAuthServiceProtocol] = None,
        cache_service: Optional[CacheService] = None
    ):
        self.user_repo = user_repo
        self.db_manager = db_manager
        self.google_calendar_oauth_service = google_calendar_oauth_service
        self.cache_service = cache_service

    async def identify_and_update_user(self, aiogram_user: AiogramUser) -> TlgUser:
        """
        Identify user from aiogram user data and update their information.
        Creates new user if doesn't exist, updates existing user with latest info.
        Always updates last_seen timestamp.

        Args:
            aiogram_user: User data from Telegram

        Returns:
            TlgUser: The identified/created user
        """
        try:
            current_time = datetime.now(dt_timezone.utc)
            user_data = self._create_user_from_aiogram(aiogram_user, current_time)

            existing_user = await self.user_repo.find_by_telegram_id(user_data.id)

            if existing_user:
                return await self._update_existing_user(user_data, existing_user, current_time)
            else:
                return await self._create_new_user(user_data, current_time)

        except Exception as e:
            logger.error(f"Error identifying/updating user {aiogram_user.id}: {e}", exc_info=True)
            raise

    def _create_user_from_aiogram(self, aiogram_user: AiogramUser, current_time: datetime) -> TlgUser:
        """Create TlgUser model from aiogram user data"""
        return TlgUser(
            id=aiogram_user.id,
            is_bot=aiogram_user.is_bot,
            first_name=aiogram_user.first_name,
            last_name=aiogram_user.last_name,
            username=aiogram_user.username,
            language_code=aiogram_user.language_code,
            last_seen=current_time,
            updated_at=current_time
        )

    async def _update_existing_user(self, user_data: TlgUser, existing_user: TlgUser, current_time: datetime) -> TlgUser:
        """Update existing user with new data while preserving important fields"""
        user_data.created_at = existing_user.created_at
        user_data.google_calendar_connected = existing_user.google_calendar_connected
        await self.user_repo.create_or_update_user(user_data)
        logger.debug(f"Updated existing user {user_data.id} with last_seen: {current_time}")
        return user_data

    async def _create_new_user(self, user_data: TlgUser, current_time: datetime) -> TlgUser:
        """Create new user and handle preferences setup"""
        logger.info(f"New user detected: {user_data.id} ({user_data.first_name})")

        # Set created_at for new user
        user_data.created_at = current_time

        # Save the new user first
        await self.user_repo.create_or_update_user(user_data)

        # Handle preferences setup
        await self._setup_user_preferences(user_data.id, user_data.language_code, current_time)

        logger.info(f"Successfully handled user {user_data.id} and preferences")
        return user_data

    async def _setup_user_preferences(self, user_id: int, language_code: Optional[str], current_time: datetime) -> None:
        """Setup preferences for new user, handling orphaned preferences case"""
        prefs_collection = self.db_manager.get_collection("preferences")
        prefs_doc = await prefs_collection.find_one({"user_id": user_id})

        existing_preferences = UserPreferences(**prefs_doc) if prefs_doc else None

        if existing_preferences and existing_preferences.timezone_set:
            # Timezone is set - keep existing preferences
            logger.info(f"Found existing preferences with timezone set for user {user_id}, preserving preferences")
            return

        # Create new preferences (either no existing preferences or timezone not set)
        if existing_preferences and not existing_preferences.timezone_set:
            logger.info(f"Found existing preferences without timezone for user {user_id}, treating as new user")

        preferences = UserPreferences(
            user_id=user_id,
            language=language_code or "en",
            timezone="UTC",  # Default to UTC
            timezone_set=False,  # User hasn't set timezone yet
            created_at=current_time,
            updated_at=current_time
        )
        await prefs_collection.insert_one(preferences.model_dump())

    async def get_user_preferences(self, user_id: int) -> Optional[UserPreferences]:
        """
        Get user preferences by user ID

        Args:
            user_id: Telegram user ID

        Returns:
            UserPreferences or None if not found
        """
        prefs_collection = self.db_manager.get_collection("preferences")
        prefs_doc = await prefs_collection.find_one({"user_id": user_id})
        return UserPreferences(**prefs_doc) if prefs_doc else None

    async def get_user_by_id(self, user_id: int) -> Optional[TlgUser]:
        """Get a user by Telegram ID (service wrapper)."""
        try:
            return await self.user_repo.find_by_telegram_id(user_id)
        except Exception as e:
            logger.error(f"Error getting user {user_id}: {e}", exc_info=True)
            return None

    async def create_or_update_user(self, user: TlgUser) -> TlgUser:
        """Create or update a user (service wrapper to repository)."""
        try:
            return await self.user_repo.create_or_update_user(user)
        except Exception as e:
            logger.error(f"Error creating/updating user {user.id}: {e}", exc_info=True)
            raise

    async def update_user_timezone(self, user_id: int, timezone: str) -> UserPreferences:
        """
        Update user's timezone preference and mark it as explicitly set

        Args:
            user_id: Telegram user ID
            timezone: IANA timezone identifier (e.g., 'America/New_York', 'Europe/Berlin')

        Returns:
            Updated UserPreferences
        """
        try:
            # Get existing preferences
            prefs_collection = self.db_manager.get_collection("preferences")
            prefs_doc = await prefs_collection.find_one({"user_id": user_id})

            current_time = datetime.now(dt_timezone.utc)

            if prefs_doc:
                # Update existing preferences
                prefs_doc["timezone"] = timezone
                prefs_doc["timezone_set"] = True
                prefs_doc["updated_at"] = current_time
                await prefs_collection.replace_one({"user_id": user_id}, prefs_doc)
                updated_preferences = UserPreferences(**prefs_doc)
            else:
                # Create new preferences if they don't exist
                preferences = UserPreferences(
                    user_id=user_id,
                    language="en",
                    timezone=timezone,
                    timezone_set=True,
                    created_at=current_time,
                    updated_at=current_time
                )
                await prefs_collection.insert_one(preferences.model_dump())
                updated_preferences = preferences

            # Invalidate user profile cache since preferences changed
            if self.cache_service:
                try:
                    await self.cache_service.invalidate_user_cache(user_id)
                    logger.debug(f"Invalidated user profile cache for user {user_id} after timezone update")
                except Exception as e:
                    logger.warning(f"Failed to invalidate user profile cache for user {user_id}: {e}")

            logger.info(f"Updated timezone for user {user_id} to {timezone}")
            return updated_preferences

        except Exception as e:
            logger.error(f"Error updating timezone for user {user_id}: {e}", exc_info=True)
            raise

    async def needs_timezone_setup(self, user_id: int) -> bool:
        """
        Check if user needs to set up their timezone

        Args:
            user_id: Telegram user ID

        Returns:
            True if user needs to set timezone, False otherwise
        """
        preferences = await self.get_user_preferences(user_id)
        if not preferences:
            return True  # No preferences means needs setup

        return not preferences.timezone_set



    async def get_user_profile(self, user_id: int) -> Optional[UserProfile]:
        """
        Get complete user profile including user data, preferences, and OAuth credentials
        Uses Cache-Aside pattern for performance optimization.

        IMPORTANT: Always validates and refreshes OAuth tokens if needed, even when loading from cache.

        Args:
            user_id: Telegram user ID

        Returns:
            UserProfile with all user data or None if user not found
        """
        try:
            # Step 1: Check cache first
            cached_profile = None
            if self.cache_service:
                try:
                    cached_data = await self.cache_service.get_cached_user_profile(user_id)
                    if cached_data:
                        # Deserialize the cached data
                        if isinstance(cached_data, str):
                            cached_profile = UserProfile.model_validate_json(cached_data)
                        else:
                            cached_profile = cached_data
                        logger.debug(f"Cache hit for user profile {user_id}")
                except Exception as e:
                    logger.warning(f"Cache read failed for user profile {user_id}: {e}")

            # Step 2: If we have cached profile, ALWAYS validate and refresh OAuth tokens
            if cached_profile:
                # Always validate OAuth credentials using the service (not just expiry check)
                # This ensures tokens are validated with Google API and refreshed if needed
                if cached_profile.google_calendar_credentials and self.google_calendar_oauth_service:
                    logger.debug(f"Validating cached OAuth tokens for user {user_id}")
                    try:
                        # Use OAuth service which does full validation (expiry + Google API check)
                        validated_credentials = await self.google_calendar_oauth_service.get_user_credentials(user_id)
                        if validated_credentials:
                            # Update cached profile with validated/refreshed credentials
                            cached_profile.google_calendar_credentials = validated_credentials
                            # Update cache with validated profile
                            if self.cache_service:
                                try:
                                    await self.cache_service.cache_user_profile(cached_profile)
                                    logger.debug(f"Updated cache with validated OAuth tokens for user {user_id}")
                                except Exception as e:
                                    logger.warning(f"Failed to update cache after token validation: {e}")
                        else:
                            # Token validation failed - clear credentials from cached profile
                            logger.warning(f"OAuth token validation failed for user {user_id}, clearing credentials")
                            cached_profile.google_calendar_credentials = None
                            if self.cache_service:
                                try:
                                    await self.cache_service.cache_user_profile(cached_profile)
                                except Exception as e:
                                    logger.warning(f"Failed to update cache after clearing invalid credentials: {e}")
                    except Exception as e:
                        logger.warning(f"Error validating OAuth tokens for cached profile: {e}")

                return cached_profile

            # Step 3: Cache miss - load from database
            # Get user data
            user = await self.user_repo.find_by_telegram_id(user_id)
            if not user:
                logger.debug(f"User {user_id} not found")
                return None

            # Get user preferences
            preferences = await self.get_user_preferences(user_id)

            # Get Google Calendar credentials if available (with automatic token validation and refresh)
            google_calendar_credentials = None
            if self.google_calendar_oauth_service:
                try:
                    # Use OAuth service which handles automatic token validation and refresh
                    # This ensures tokens are validated with Google API and refreshed if needed
                    google_calendar_credentials = await self.google_calendar_oauth_service.get_user_credentials(user_id)
                except Exception as e:
                    logger.warning(f"Error loading Google Calendar credentials for user {user_id}: {e}")

            # Create UserProfile
            user_profile = UserProfile(
                user=user,
                preferences=preferences,
                google_calendar_credentials=google_calendar_credentials
            )

            # Step 4: Populate cache (best effort)
            if self.cache_service:
                try:
                    await self.cache_service.cache_user_profile(user_profile)
                    logger.debug(f"Cached user profile {user_id} after database read")
                except Exception as e:
                    logger.warning(f"Failed to cache user profile {user_id}: {e}")

            logger.debug(f"Loaded user profile for user {user_id}")
            return user_profile

        except Exception as e:
            logger.error(f"Error loading user profile for user {user_id}: {e}", exc_info=True)
            return None

    async def needs_google_calendar_setup(self, user_id: int) -> bool:
        """
        Check if user needs Google Calendar setup

        Args:
            user_id: Telegram user ID

        Returns:
            True if user has timezone set but no Google Calendar credentials
        """
        try:
            user_profile = await self.get_user_profile(user_id)
            if not user_profile:
                return False

            return user_profile.needs_google_calendar_setup()

        except Exception as e:
            logger.error(f"Error checking Google Calendar setup need for user {user_id}: {e}", exc_info=True)
            return False

    async def initiate_google_calendar_oauth(self, user_id: int) -> Optional[str]:
        """
        Initiate Google Calendar OAuth flow for user

        Args:
            user_id: Telegram user ID

        Returns:
            OAuth authorization URL or None if initiation failed
        """
        if not self.google_calendar_oauth_service:
            logger.warning("Google Calendar OAuth service not available")
            return None

        try:
            auth_url = await self.google_calendar_oauth_service.get_authorization_url(user_id)
            logger.info(f"Generated OAuth authorization URL for user {user_id}")
            return auth_url

        except Exception as e:
            logger.error(f"Error initiating OAuth flow for user {user_id}: {e}", exc_info=True)
            return None

    async def complete_google_calendar_oauth(self, user_id: int, authorization_code: str, state: Optional[str] = None) -> bool:
        """
        Complete Google Calendar OAuth flow and update user's connection status

        Args:
            user_id: Telegram user ID
            authorization_code: Authorization code from OAuth callback
            state: State parameter for CSRF protection

        Returns:
            True if OAuth completion was successful, False otherwise
        """
        if not self.google_calendar_oauth_service:
            logger.warning("Google Calendar OAuth service not available")
            return False

        try:
            success = await self.google_calendar_oauth_service.handle_oauth_callback(
                user_id, authorization_code, state
            )

            if success:
                # Update user's Google Calendar connection status
                await self._update_google_calendar_connection_status(user_id, True)
                logger.info(f"Successfully completed Google Calendar OAuth for user {user_id}")
            else:
                logger.warning(f"Failed to complete Google Calendar OAuth for user {user_id}")

            return success

        except Exception as e:
            logger.error(f"Error completing OAuth flow for user {user_id}: {e}", exc_info=True)
            return False

    async def revoke_google_calendar_access(self, user_id: int) -> bool:
        """
        Revoke user's Google Calendar access and update connection status

        Args:
            user_id: Telegram user ID

        Returns:
            True if revocation was successful, False otherwise
        """
        if not self.google_calendar_oauth_service:
            logger.warning("Google Calendar OAuth service not available")
            return False

        try:
            success = await self.google_calendar_oauth_service.revoke_user_access(user_id)

            if success:
                # Update user's Google Calendar connection status
                await self._update_google_calendar_connection_status(user_id, False)
                logger.info(f"Successfully revoked Google Calendar access for user {user_id}")
            else:
                logger.debug(f"No Google Calendar access to revoke for user {user_id}")

            return success

        except Exception as e:
            logger.error(f"Error revoking Google Calendar access for user {user_id}: {e}", exc_info=True)
            return False

    async def _update_google_calendar_connection_status(self, user_id: int, connected: bool) -> None:
        """
        Update user's Google Calendar connection status in the database

        Args:
            user_id: Telegram user ID
            connected: Whether Google Calendar is connected
        """
        try:
            # Get current user data
            user = await self.user_repo.find_by_telegram_id(user_id)
            if not user:
                logger.warning(f"User {user_id} not found when updating Google Calendar connection status")
                return

            # Update the connection status
            user.google_calendar_connected = connected
            user.updated_at = datetime.now(dt_timezone.utc)

            # Save updated user
            await self.user_repo.create_or_update_user(user)

            logger.info(f"Updated Google Calendar connection status for user {user_id}: {connected}")

        except Exception as e:
            logger.error(f"Error updating Google Calendar connection status for user {user_id}: {e}", exc_info=True)
            raise


