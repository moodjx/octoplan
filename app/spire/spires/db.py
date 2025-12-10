"""DBSpire: manages database connection and DB operations at the Spire level.

Following Vert.x 5-inspired single responsibility principle:
- DBSpire is the SOLE OWNER of MongoDB connection and ALL DB operations
- CacheSpire owns Memcached connection (cache layer)
- Clean separation of concerns

Responsibilities:
- Connects to MongoDB in on_start (Vert.x Verticle style)
- Handles ALL DB operations via EventBus request/reply pattern
- No other Spire should access MongoDB directly
- Subscribes to DB events for all CRUD operations

Architecture:
- CalendarAgentSpire publishes DB events (e.g., db.user.get_profile)
- DBSpire handles the event and performs DB operations
- DBSpire returns results via EventBus.request() return value
- Eliminates service/repository layers for simple CRUD
"""
from __future__ import annotations

from typing import Any, Dict, Optional
from datetime import datetime, timezone as dt_timezone

from app.spire.base import Spire
from app.spire.events import (
    DB_PERSIST_CHAT,
    DB_USER_GET_PROFILE,
    DB_USER_IDENTIFY_AND_UPDATE,
    DB_MESSAGE_SAVE,
    DB_CHAT_SAVE,
    DB_USER_UPDATE_TIMEZONE,
    DB_USER_NEEDS_CALENDAR_SETUP,
    DB_MESSAGE_PROCESS,
    CONVERSATION_HISTORY_LOAD,
    CONVERSATION_HISTORY_SAVE,
    CONVERSATION_SUMMARY_CREATE,
    Message,
    DBUserIdentifyRequest,
    DBChatSaveRequest,
    DBMessageSaveRequest,
    DBUserGetProfileRequest,
    DBUserUpdateTimezoneRequest,
    DBMessageProcessRequest,
    ConversationHistoryLoadRequest,
    ConversationHistoryLoadResponse,
    ConversationHistorySaveRequest,
    ConversationSummaryCreateRequest,
)
from app.core.chat.chat_model import TlgChat
from app.core.user.user_model import TlgUser
from app.core.user.user_profile_model import UserProfile
from app.core.preferences.preferences_model import UserPreferences
from app.core.message.message_model import TlgMessage
from app.core.conversation import ConversationMessage
from app.utils.logger import get_logger

# Infrastructure
from app.spire_modules.connections.mongodb.connection import DatabaseManager

# Keep only repositories with complex logic (caching, OAuth token refresh)
from app.repositories.user_repository import UserRepository
from app.repositories.message_repository import MessageRepository
from app.repositories.google_calendar_repository import GoogleCalendarCredentialsRepository

logger = get_logger(__name__)


class DBSpire(Spire):
    """
    DBSpire is the SOLE OWNER of MongoDB and ALL database operations.

    All DB access goes through DBSpire via EventBus request/reply pattern.
    No other Spire should access MongoDB directly.

    Event-Driven Architecture:
    - Other Spires publish DB events (e.g., db.user.get_profile)
    - DBSpire handles events and returns results via EventBus.request()
    - Eliminates service/repository layers for simple CRUD
    - Keeps only complex repositories (UserRepository, MessageRepository, GoogleCalendarCredentialsRepository)
    """

    def __init__(self) -> None:
        self._db_manager: Optional[DatabaseManager] = None
        self._cache_service: Optional[Any] = None
        self._user_repo: Optional[UserRepository] = None
        self._message_repo: Optional[MessageRepository] = None
        self._gcal_repo: Optional[GoogleCalendarCredentialsRepository] = None

    async def on_start(self) -> None:
        cfg = self.config
        assert cfg is not None, "Runtime config not available"

        # 1) Connect to MongoDB and create indexes
        self._db_manager = DatabaseManager(cfg.mongo)
        await self._db_manager.connect()
        await self._db_manager.create_indexes()
        self.runtime.register_service("database_manager", self._db_manager)
        logger.info("DBSpire connected to MongoDB and registered database_manager")

        # 2) Get cache_service from runtime (provided by CacheSpire)
        # CacheSpire must be spawned before DBSpire in the application startup
        self._cache_service = self.runtime.service("cache_service")
        logger.info("DBSpire retrieved cache_service from runtime")

        # 3) Build only complex repositories (with caching, OAuth token refresh)
        # Simple CRUD operations are handled directly in event handlers
        self._user_repo = UserRepository(self._db_manager, self._cache_service)
        self._message_repo = MessageRepository(self._db_manager, self._cache_service)
        self._gcal_repo = GoogleCalendarCredentialsRepository(self._db_manager, cache_service=self._cache_service)

        # Provide client credentials required by repository for model reconstruction
        self._gcal_repo.set_client_credentials(
            cfg.mcp_calendar_service_account_oauth_client_id,
            cfg.mcp_calendar_service_account_oauth_client_secret,
        )

        # Register repositories for services that still need them (e.g., OAuth service in CalendarAPISpire)
        self.runtime.register_service("user_repository", self._user_repo)
        self.runtime.register_service("message_repository", self._message_repo)
        self.runtime.register_service("google_calendar_credentials_repository", self._gcal_repo)
        logger.info("DBSpire registered complex repositories")

        # 4) Subscribe to DB events - DBSpire handles ALL DB operations
        self.event_bus.subscribe(DB_USER_GET_PROFILE, self._on_get_user_profile)
        self.event_bus.subscribe(DB_USER_IDENTIFY_AND_UPDATE, self._on_identify_and_update_user)
        self.event_bus.subscribe(DB_MESSAGE_SAVE, self._on_save_message)
        self.event_bus.subscribe(DB_CHAT_SAVE, self._on_save_chat)
        self.event_bus.subscribe(DB_PERSIST_CHAT, self._on_persist_chat)  # Legacy event
        self.event_bus.subscribe(DB_MESSAGE_PROCESS, self._on_process_message)  # Atomic message processing

        # User preferences events
        self.event_bus.subscribe(DB_USER_UPDATE_TIMEZONE, self._on_update_user_timezone)
        self.event_bus.subscribe(DB_USER_NEEDS_CALENDAR_SETUP, self._on_needs_calendar_setup)

        # Conversation history events
        self.event_bus.subscribe(CONVERSATION_HISTORY_LOAD, self._on_load_conversation_history)
        self.event_bus.subscribe(CONVERSATION_HISTORY_SAVE, self._on_save_conversation_message)

        logger.info("DBSpire subscribed to all DB events")

    async def on_stop(self) -> None:
        """Clean shutdown of MongoDB connection."""
        logger.info("DBSpire stopping...")
        try:
            if self._db_manager:
                await self._db_manager.disconnect()
                logger.info("DBSpire disconnected from MongoDB")
        except Exception as e:
            logger.warning(f"Error disconnecting DB: {e}")
        logger.info("DBSpire stopped")

    # ========== DB Event Handlers ==========
    # DBSpire is the sole owner of DB operations
    # All handlers use EventBus.request() return value pattern

    async def _on_get_user_profile(self, _: str, message: Message) -> Optional[UserProfile]:
        """
        Get complete user profile including user data, preferences, and OAuth credentials.
        Uses Cache-Aside pattern for performance optimization.

        IMPORTANT: This method only fetches raw credentials from the database.
        Token validation and refresh is handled by CalendarAPISpire via OAUTH_VALIDATE_TOKEN event.

        Message format: DBUserGetProfileRequest (as dict)
        Returns: UserProfile or None
        """
        try:
            if not isinstance(message, dict):
                logger.warning("DB_USER_GET_PROFILE expects dict message")
                return None

            # Parse typed request
            try:
                request = DBUserGetProfileRequest(**message)
            except Exception as e:
                logger.error(f"Failed to parse DBUserGetProfileRequest: {e}")
                return None

            user_id = request.user_id

            # Step 1: Check cache first
            cached_profile = None
            if self._cache_service:
                try:
                    cached_data = await self._cache_service.get_cached_user_profile(user_id)
                    if cached_data:
                        if isinstance(cached_data, str):
                            cached_profile = UserProfile.model_validate_json(cached_data)
                        else:
                            cached_profile = cached_data
                        logger.debug(f"Cache hit for user profile {user_id}")
                except Exception as e:
                    logger.warning(f"Cache read failed for user profile {user_id}: {e}")

            # Step 2: If we have cached profile, return it
            # Token validation is handled separately by CalendarAPISpire
            if cached_profile:
                logger.debug(f"Loaded user profile for user {user_id} from cache")
                return cached_profile

            # Step 3: Cache miss - load from database
            user = await self._user_repo.find_by_telegram_id(user_id)
            if not user:
                logger.debug(f"User {user_id} not found")
                return None

            # Get user preferences directly from DB
            prefs_collection = self._db_manager.get_collection("preferences")
            prefs_doc = await prefs_collection.find_one({"user_id": user_id})
            preferences = None
            if prefs_doc:
                prefs_doc.pop("_id", None)
                preferences = UserPreferences(**prefs_doc)

            # Get Google Calendar credentials from repository (raw, no validation)
            # Token validation is handled separately by CalendarAPISpire
            google_calendar_credentials = None
            try:
                google_calendar_credentials = await self._gcal_repo._find_by_user_id(user_id)
                if google_calendar_credentials:
                    logger.debug(f"Loaded raw Google Calendar credentials for user {user_id}")
            except Exception as e:
                logger.warning(f"Error loading Google Calendar credentials for user {user_id}: {e}")

            # Create UserProfile
            user_profile = UserProfile(
                user=user,
                preferences=preferences,
                google_calendar_credentials=google_calendar_credentials
            )

            # Step 4: Populate cache (best effort)
            if self._cache_service:
                try:
                    await self._cache_service.cache_user_profile(user_profile)
                    logger.debug(f"Cached user profile {user_id} after database read")
                except Exception as e:
                    logger.warning(f"Failed to cache user profile {user_id}: {e}")

            logger.debug(f"Loaded user profile for user {user_id} : {user_profile}")
            return user_profile

        except Exception as e:
            logger.error(f"Error loading user profile: {e}", exc_info=True)
            return None

    async def _on_identify_and_update_user(self, _: str, message: Message) -> Optional[TlgUser]:
        """
        Identify user from typed request and update their information.
        Creates new user if doesn't exist, updates existing user with latest info.
        Always updates last_seen timestamp.

        Message format: DBUserIdentifyRequest (as dict)
        Returns: TlgUser or None
        """
        try:
            if not isinstance(message, dict):
                logger.warning("DB_USER_IDENTIFY_AND_UPDATE expects dict message")
                return None

            # Parse typed request
            try:
                request = DBUserIdentifyRequest(**message)
            except Exception as e:
                logger.error(f"Failed to parse DBUserIdentifyRequest: {e}")
                return None

            current_time = datetime.now(dt_timezone.utc)

            # Create TlgUser model from typed request
            user_data = TlgUser(
                id=request.user_id,
                is_bot=request.is_bot,
                first_name=request.first_name,
                last_name=request.last_name,
                username=request.username,
                language_code=request.language_code,
                last_seen=current_time,
                updated_at=current_time
            )

            existing_user = await self._user_repo.find_by_telegram_id(user_data.id)

            if existing_user:
                # Update existing user
                user_data.created_at = existing_user.created_at
                user_data.google_calendar_connected = existing_user.google_calendar_connected
                await self._user_repo.create_or_update_user(user_data)
                logger.debug(f"Updated existing user {user_data.id} with last_seen: {current_time}")
                return user_data
            else:
                # Create new user
                logger.info(f"New user detected: {user_data.id} ({user_data.first_name})")
                user_data.created_at = current_time
                await self._user_repo.create_or_update_user(user_data)

                # Create default preferences
                prefs_collection = self._db_manager.get_collection("preferences")
                preferences = UserPreferences(
                    user_id=user_data.id,
                    language=user_data.language_code or "en",
                    timezone="UTC",
                    timezone_set=False,
                    created_at=current_time,
                    updated_at=current_time
                )
                await prefs_collection.insert_one(preferences.model_dump())
                logger.info(f"Successfully created user {user_data.id} and preferences")
                return user_data

        except Exception as e:
            logger.error(f"Error identifying/updating user: {e}", exc_info=True)
            return None

    async def _on_save_message(self, _: str, message: Message) -> Optional[TlgMessage]:
        """
        Save a message to the database using Write-Through Cache pattern.

        Message format: DBMessageSaveRequest (as dict)
        Returns: TlgMessage or None
        """
        try:
            if not isinstance(message, dict):
                logger.warning("DB_MESSAGE_SAVE expects dict message")
                return None

            # Parse typed request
            try:
                request = DBMessageSaveRequest(**message)
            except Exception as e:
                logger.error(f"Failed to parse DBMessageSaveRequest: {e}")
                return None

            # Create TlgMessage model from typed request
            tlg_message = TlgMessage(
                message_id=request.message_id,
                chat_id=request.chat_id,
                from_user_id=request.from_user_id,
                date=request.date,
                text=request.text,
                is_bot_message=request.is_bot_message
            )

            # Step 1: Save to MongoDB (primary store) - MUST succeed
            await self._message_repo.create_message(tlg_message)
            logger.debug(f"Message {tlg_message.message_id} saved to MongoDB")

            # Step 2: Update Memcached cache (best effort - don't fail if cache is down)
            if self._cache_service:
                try:
                    await self._cache_service.cache_message(tlg_message)
                    logger.debug(f"Message {tlg_message.message_id} cached in Memcached")
                except Exception as e:
                    logger.warning(f"Failed to cache message {tlg_message.message_id}: {e}")

            return tlg_message

        except Exception as e:
            logger.error(f"Error saving message: {e}", exc_info=True)
            return None

    async def _on_save_chat(self, _: str, message: Message) -> Optional[TlgChat]:
        """
        Save or update chat information directly in MongoDB.

        Message format: DBChatSaveRequest (as dict)
        Returns: TlgChat or None
        """
        try:
            if not isinstance(message, dict):
                logger.warning("DB_CHAT_SAVE expects dict message")
                return None

            # Parse typed request
            try:
                request = DBChatSaveRequest(**message)
            except Exception as e:
                logger.error(f"Failed to parse DBChatSaveRequest: {e}")
                return None

            # Create TlgChat model from typed request
            chat = TlgChat(
                id=request.chat_id,
                type=request.chat_type,
                title=request.title,
                username=request.username,
                first_name=request.first_name,
                last_name=request.last_name
            )

            # Save or update the chat directly in MongoDB
            chats_collection = self._db_manager.get_collection("chats")
            existing_chat = await chats_collection.find_one({"id": chat.id})

            if existing_chat:
                # Update existing chat
                update_data = chat.model_dump(exclude_unset=True)
                await chats_collection.update_one({"id": chat.id}, {"$set": update_data})
                logger.info(f"Updated chat {chat.id}")
            else:
                # Create new chat
                await chats_collection.insert_one(chat.model_dump())
                logger.info(f"Created new chat {chat.id}")

            return chat

        except Exception as e:
            logger.error(f"Error saving chat: {e}", exc_info=True)
            return None

    async def _on_persist_chat(self, _: str, message: Message) -> None:
        """
        Legacy event handler for DB_PERSIST_CHAT.
        Kept for backward compatibility.
        """
        try:
            payload: Dict[str, Any] = message if isinstance(message, dict) else {}
            chat_data = payload.get("chat") or payload

            # Validate and coerce required fields
            raw_id = chat_data.get("id")
            raw_type = chat_data.get("type")
            if raw_id is None or raw_type is None:
                logger.warning("DB_PERSIST_CHAT missing required chat.id or chat.type")
                return
            try:
                chat_id: int = int(raw_id)
            except Exception:
                logger.warning(f"DB_PERSIST_CHAT invalid chat.id: {raw_id}")
                return
            if raw_type not in ("private", "group", "supergroup", "channel"):
                logger.warning(f"DB_PERSIST_CHAT invalid chat.type: {raw_type}")
                return
            chat_type = raw_type  # type: ignore[assignment]

            chat = TlgChat(
                id=chat_id,
                type=chat_type,  # Literal enforced by validation above
                title=chat_data.get("title"),
                username=chat_data.get("username"),
                first_name=chat_data.get("first_name"),
                last_name=chat_data.get("last_name"),
            )

            # Use the new _on_save_chat handler
            await self._on_save_chat("", {"aiogram_chat": None, **chat.model_dump()})
            logger.info(f"Persisted chat {chat.id}")
        except Exception as e:
            logger.error(f"DBSpire failed to persist chat: {e}", exc_info=True)

    async def _on_process_message(self, _: str, message: Message) -> Optional[Dict[str, Any]]:
        """
        Atomically process a message: identify user, save message, save chat, get profile.

        This consolidates 4 separate DB operations into a single atomic request to reduce
        redundant cache lookups and database queries.

        Message format: DBMessageProcessRequest (as dict)
        Returns: Dict with keys: user, saved_message, user_profile, chat
        """
        try:
            if not isinstance(message, dict):
                logger.warning("DB_MESSAGE_PROCESS expects dict message")
                return None

            # Parse typed request
            try:
                request = DBMessageProcessRequest(**message)
            except Exception as e:
                logger.error(f"Failed to parse DBMessageProcessRequest: {e}")
                return None

            logger.debug(f"Processing message atomically for user {request.user_id}")

            # 1. Identify/create user
            user_identify_request = DBUserIdentifyRequest(
                user_id=request.user_id,
                is_bot=request.user_is_bot,
                first_name=request.user_first_name,
                last_name=request.user_last_name,
                username=request.user_username,
                language_code=request.user_language_code,
            )
            user = await self._on_identify_and_update_user("", user_identify_request.model_dump())

            # 2. Save message
            message_save_request = DBMessageSaveRequest(
                message_id=request.message_id,
                chat_id=request.chat_id,
                from_user_id=request.user_id,
                date=request.date,
                text=request.text,
                is_bot_message=False,
            )
            saved_message = await self._on_save_message("", message_save_request.model_dump())

            # 3. Save chat
            chat_save_request = DBChatSaveRequest(
                chat_id=request.chat_id,
                chat_type=request.chat_type,
                title=request.chat_title,
                username=request.chat_username,
                first_name=request.chat_first_name,
                last_name=request.chat_last_name,
            )
            chat = await self._on_save_chat("", chat_save_request.model_dump())

            # 4. Get user profile (with credentials, but without token validation)
            # Token validation is handled separately by CalendarAPISpire
            profile_request = DBUserGetProfileRequest(user_id=request.user_id)
            user_profile = await self._on_get_user_profile("", profile_request.model_dump())

            logger.info(f"Atomically processed message for user {request.user_id}")

            return {
                "user": user,
                "saved_message": saved_message,
                "user_profile": user_profile,
                "chat": chat,
            }

        except Exception as e:
            logger.error(f"Error processing message atomically: {e}", exc_info=True)
            return None

    # ========== User Preferences and OAuth Event Handlers ==========

    async def _on_update_user_timezone(self, _: str, message: Message) -> Optional[UserPreferences]:
        """
        Update user's timezone preference and mark it as explicitly set.

        Message format: {"user_id": int, "timezone": str}
        Returns: Updated UserPreferences or None
        """
        try:
            user_id = message.get("user_id") if isinstance(message, dict) else None
            timezone = message.get("timezone") if isinstance(message, dict) else None

            if not user_id or not timezone:
                logger.warning("DB_USER_UPDATE_TIMEZONE missing user_id or timezone")
                return None

            # Get existing preferences directly from DB
            prefs_collection = self._db_manager.get_collection("preferences")
            prefs_doc = await prefs_collection.find_one({"user_id": user_id})

            current_time = datetime.now(dt_timezone.utc)

            if prefs_doc:
                # Update existing preferences
                prefs_doc["timezone"] = timezone
                prefs_doc["timezone_set"] = True
                prefs_doc["updated_at"] = current_time
                await prefs_collection.replace_one({"user_id": user_id}, prefs_doc)
                preferences = UserPreferences(**prefs_doc)
            else:
                # Create new preferences
                preferences = UserPreferences(
                    user_id=user_id,
                    language="en",
                    timezone=timezone,
                    timezone_set=True,
                    created_at=current_time,
                    updated_at=current_time
                )
                await prefs_collection.insert_one(preferences.model_dump())

            # Invalidate user profile cache
            if self._cache_service:
                try:
                    await self._cache_service.invalidate_user_cache(user_id)
                    logger.debug(f"Invalidated user profile cache for user {user_id} after timezone update")
                except Exception as e:
                    logger.warning(f"Failed to invalidate user profile cache for user {user_id}: {e}")

            logger.info(f"Updated timezone for user {user_id} to {timezone}")
            return preferences

        except Exception as e:
            logger.error(f"DBSpire failed to update timezone: {e}", exc_info=True)
            return None

    async def _on_needs_calendar_setup(self, _: str, message: Message) -> bool:
        """
        Check if user needs Google Calendar setup.

        Message format: {"user_id": int}
        Returns: True if user has timezone set but no Google Calendar credentials
        """
        try:
            user_id = message.get("user_id") if isinstance(message, dict) else None
            if not user_id:
                logger.warning("DB_USER_NEEDS_CALENDAR_SETUP missing user_id")
                return False

            # Get user profile
            user_profile = await self._on_get_user_profile("", {"user_id": user_id})
            if not user_profile:
                return False

            return user_profile.needs_google_calendar_setup()

        except Exception as e:
            logger.error(f"DBSpire failed to check calendar setup need: {e}", exc_info=True)
            return False

    # ========== Conversation History Event Handlers ==========
    # Simple CRUD operations for conversation messages (no repository needed)

    async def _on_load_conversation_history(self, _: str, message: Message) -> Optional[ConversationHistoryLoadResponse]:
        """
        Load conversation history from MongoDB with pagination support.

        This is used by LLMSpire to load conversation context on-demand.
        Messages are returned in chronological order (oldest first).

        Message format: ConversationHistoryLoadRequest (as dict)
        Returns: ConversationHistoryLoadResponse with messages in Gemini format
        """
        try:
            if not isinstance(message, dict):
                logger.warning("CONVERSATION_HISTORY_LOAD expects dict message")
                return None

            # Parse typed request
            try:
                request = ConversationHistoryLoadRequest(**message)
            except Exception as e:
                logger.error(f"Failed to parse ConversationHistoryLoadRequest: {e}")
                return None

            # Get conversation_messages collection
            collection = self._db_manager.get_collection("conversation_messages")

            # Query for messages in this conversation
            query = {
                "user_id": request.user_id,
                "chat_id": request.chat_id
            }

            # Count total messages
            total_count = await collection.count_documents(query)

            # Load messages with pagination (oldest first)
            cursor = collection.find(query).sort("created_at", 1).skip(request.offset).limit(request.limit)
            documents = await cursor.to_list(length=request.limit)

            # Convert to ConversationMessage models and then to Gemini format
            messages = []
            for doc in documents:
                doc.pop("_id", None)  # Remove MongoDB _id field
                conv_msg = ConversationMessage(**doc)
                messages.append(conv_msg.to_gemini_format())

            has_more = (request.offset + len(messages)) < total_count

            logger.debug(
                f"Loaded {len(messages)} conversation messages for user {request.user_id}, "
                f"chat {request.chat_id} (offset={request.offset}, total={total_count})"
            )

            return ConversationHistoryLoadResponse(
                messages=messages,
                total_count=total_count,
                has_more=has_more
            )

        except Exception as e:
            logger.error(f"DBSpire failed to load conversation history: {e}", exc_info=True)
            return None

    async def _on_save_conversation_message(self, _: str, message: Message) -> bool:
        """
        Save a conversation message to MongoDB.

        This is used by LLMSpire to persist conversation messages after each turn.

        Message format: ConversationHistorySaveRequest (as dict)
        Returns: True if successful, False otherwise
        """
        try:
            if not isinstance(message, dict):
                logger.warning("CONVERSATION_HISTORY_SAVE expects dict message")
                return False

            # Parse typed request
            try:
                request = ConversationHistorySaveRequest(**message)
            except Exception as e:
                logger.error(f"Failed to parse ConversationHistorySaveRequest: {e}")
                return False

            # Create ConversationMessage model
            conv_msg = ConversationMessage(
                user_id=request.user_id,
                chat_id=request.chat_id,
                role=request.role,
                content=request.content,
                function_calls=request.function_calls,
                tool_results=request.tool_results,
                created_at=datetime.now(dt_timezone.utc)
            )

            # Save to MongoDB
            collection = self._db_manager.get_collection("conversation_messages")
            await collection.insert_one(conv_msg.model_dump())

            logger.debug(
                f"Saved conversation message for user {request.user_id}, "
                f"chat {request.chat_id}, role={request.role}"
            )

            return True

        except Exception as e:
            logger.error(f"DBSpire failed to save conversation message: {e}", exc_info=True)
            return False



