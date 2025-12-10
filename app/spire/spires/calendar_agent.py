from __future__ import annotations

from typing import Any
import time
from datetime import datetime, timezone

from app.spire.base import Spire
from app.spire.events import (
    TELEGRAM_MESSAGE_RECEIVED,
    CONVERSATION_RESPONSE_READY,
    DB_MESSAGE_PROCESS,
    DB_MESSAGE_SAVE,
    LLM_CONVERSATION_PROCESS,
    OAUTH_VALIDATE_TOKEN,
    TelegramMessageReceived,
    ConversationResponseReady,
    DBMessageSaveRequest,
    db_message_process_from_telegram_message,
    llm_conversation_request_from_models,
)
from app.utils.logger import get_logger
from app.utils.telegram_formatter import TelegramFormatter
from app.utils.error_handler import ExternalAPIError
from app.spire.telegram import Messages, Keyboards

logger = get_logger(__name__)


class CalendarAgentSpire(Spire):
    """Consumes Telegram messages and orchestrates conversations.

    Event-Driven Pipeline per message:
    1. Convert raw Telegram message to typed TelegramMessageReceived event
    2. ATOMIC: Process message via DBSpire (DB_MESSAGE_PROCESS) which handles:
       - Identify and update user
       - Save chat
       - Save message
       - Load UserProfile
    3. Validate OAuth tokens if user has Google Calendar credentials
    4. Check if message is a command and handle accordingly
    5. Check onboarding state (timezone, Google Calendar)
    6. Run conversation via LLMSpire (LLM_CONVERSATION_PROCESS) if fully onboarded
    7. Save bot response via DBSpire (DB_MESSAGE_SAVE)
    8. Publish CONVERSATION_RESPONSE_READY for TelegramSpire to send

    Onboarding Flow:
    - New users without timezone: Show timezone setup prompt
    - Users with timezone but no Google Calendar: Show calendar setup prompt
    - Fully onboarded users: Process through LLMSpire

    Architecture:
    - Uses typed event bus messages (Pydantic models) for type safety
    - CalendarAgentSpire does NOT call services directly
    - All DB operations go through DBSpire via EventBus.request_with_timeout()
    - All LLM operations go through LLMSpire via EventBus.request_with_timeout()
    - DBSpire is the sole owner of MongoDB
    - LLMSpire is the sole owner of Gemini/MCP
    - All Spire-to-Spire communication is via EventBus (no direct service calls)

    Performance:
    - Uses atomic DB operations to reduce redundant cache lookups and queries
    - Multiple users can be processed concurrently without blocking
    """

    async def on_start(self) -> None:
        # Subscribe to incoming Telegram messages
        self.event_bus.subscribe(TELEGRAM_MESSAGE_RECEIVED, self._on_message)
        logger.info("CalendarAgentSpire subscribed to TELEGRAM_MESSAGE_RECEIVED")

    async def on_stop(self) -> None:
        # No-op for now
        pass

    async def _on_message(self, _: str, message: Any) -> None:
        """Handle incoming Telegram messages with parallelized operations.

        This method orchestrates the message processing pipeline:
        1. Parse and validate the typed TelegramMessageReceived event (validates all required fields)
        2. Execute parallel operations (user identification, chat/message save, profile fetch)
        3. Route to command handler or onboarding flow if needed
        4. Process through LLM and publish response

        Note: After _parse_message returns a valid TelegramMessageReceived, all required fields
        (including text) are guaranteed to be present and valid by Pydantic validation.
        """
        # Parse and validate message (validates all required fields including non-empty text)
        typed_message = self._parse_message(message)
        if not typed_message:
            return  # Invalid message, already logged

        try:
            # Execute parallel operations and validate results
            user, saved_message, user_profile = await self._execute_parallel_operations(typed_message)
            if not all([user, saved_message, user_profile]):
                return  # Error already handled in helper

            # Validate OAuth tokens if user has Google Calendar credentials
            if user_profile.google_calendar_credentials:
                user_profile = await self._validate_and_update_tokens(user_profile)

            # Route based on message type and user state
            if typed_message.text.startswith('/'):
                await self._handle_command(typed_message, user_profile)
                return

            if not user_profile.has_timezone_set:
                logger.info(f"User {user_profile.user_id} needs timezone setup")
                await self._handle_timezone_setup_required(typed_message)
                return

            if not user_profile.has_google_calendar:
                logger.info(f"User {user_profile.user_id} needs Google Calendar setup")
                await self._handle_google_calendar_setup_required(typed_message)
                return

            # Process through LLM and publish response
            await self._process_and_respond(typed_message, saved_message, user_profile)

        except ExternalAPIError as e:
            logger.error(f"External API error while handling message: {e}")
            await self._send_error(typed_message)
        except Exception as e:
            logger.error(f"Unhandled error in CalendarAgentSpire: {e}", exc_info=True)
            await self._send_error(typed_message)

    def _parse_message(self, message: Any) -> TelegramMessageReceived | None:
        """Parse and validate incoming message from event bus.

        This is the single validation point for all incoming messages.
        Pydantic validates all required fields including non-empty text.

        Returns:
            Parsed and validated TelegramMessageReceived, or None if invalid.
            If a valid instance is returned, all required fields are guaranteed to exist.
        """
        if not isinstance(message, dict):
            logger.warning("Received non-dict message payload; skipping")
            return None

        try:
            # Pydantic validates all required fields including text (min_length=1)
            return TelegramMessageReceived(**message)
        except Exception as e:
            logger.error(f"Failed to parse TelegramMessageReceived: {e}")
            return None

    async def _execute_parallel_operations(
        self,
        typed_message: TelegramMessageReceived
    ) -> tuple[Any, Any, Any]:
        """Execute atomic database operation for message processing.

        Makes a single call to DBSpire that atomically handles:
        - User identification and update
        - Message save
        - Chat save
        - User profile fetch

        This replaces 4 separate DB calls with 1 atomic operation, reducing
        redundant cache lookups and database queries.

        Returns:
            Tuple of (user, saved_message, user_profile) or (None, None, None) on error
        """
        default_timeout = self.config.spire.db_request_timeout

        # Prepare atomic message processing request
        process_req = db_message_process_from_telegram_message(typed_message)

        # Execute atomic operation
        try:
            result = await self.event_bus.request_with_timeout(
                DB_MESSAGE_PROCESS,
                process_req.model_dump(),
                timeout=default_timeout,
                operation_name="Atomic message processing"
            )

            if not result or not isinstance(result, dict):
                logger.error("DB_MESSAGE_PROCESS returned invalid result")
                await self._send_error(
                    typed_message,
                    "Sorry, I'm having trouble accessing the database. Please try again in a moment."
                )
                return None, None, None

            # Extract results
            user = result.get("user")
            saved_message = result.get("saved_message")
            user_profile = result.get("user_profile")

            # Validate critical results
            if not user:
                logger.error("DB_MESSAGE_PROCESS failed to identify user")
                await self._send_error(
                    typed_message,
                    "Sorry, I'm having trouble accessing the database. Please try again in a moment."
                )
                return None, None, None

            if not saved_message:
                logger.error("DB_MESSAGE_PROCESS failed to save message")
                await self._send_error(
                    typed_message,
                    "Sorry, I couldn't save your message. Please try again."
                )
                return None, None, None

            if not user_profile:
                logger.error("DB_MESSAGE_PROCESS failed to fetch user profile")
                await self._send_error(
                    typed_message,
                    "Sorry, I couldn't load your profile. Please try again."
                )
                return None, None, None

            logger.debug(f"Atomically processed message for user {typed_message.user_id}")
            return user, saved_message, user_profile

        except Exception as e:
            logger.error(f"Error in atomic message processing: {e}", exc_info=True)
            await self._send_error(
                typed_message,
                "Sorry, I'm having trouble processing your message. Please try again in a moment."
            )
            return None, None, None

    async def _validate_and_update_tokens(self, user_profile: Any) -> Any:
        """
        Validate OAuth tokens via CalendarAPISpire and update user profile.

        Args:
            user_profile: UserProfile with potentially stale credentials

        Returns:
            Updated UserProfile with validated credentials or None if validation failed
        """
        try:
            default_timeout = self.config.spire.db_request_timeout

            # Request token validation from CalendarAPISpire
            validated_credentials = await self.event_bus.request_with_timeout(
                OAUTH_VALIDATE_TOKEN,
                {"user_id": user_profile.user_id},
                timeout=default_timeout,
                operation_name="OAuth token validation"
            )

            # Update user profile with validated credentials
            if validated_credentials:
                user_profile.google_calendar_credentials = validated_credentials
                logger.debug(f"Updated user profile with validated credentials for user {user_profile.user_id}")
            else:
                # Token validation failed - clear credentials
                logger.warning(f"Token validation failed for user {user_profile.user_id}, clearing credentials")
                user_profile.google_calendar_credentials = None

            return user_profile

        except Exception as e:
            logger.error(f"Error validating tokens: {e}", exc_info=True)
            # On error, clear credentials to be safe
            user_profile.google_calendar_credentials = None
            return user_profile

    async def _process_and_respond(
        self,
        typed_message: TelegramMessageReceived,
        saved_message: Any,
        user_profile: Any
    ) -> None:
        """Process message through LLM and publish response.

        Args:
            typed_message: The original Telegram message
            saved_message: The saved message from database (TlgMessage model)
            user_profile: The user's profile (UserProfile model)
        """
        # Create lightweight, validated LLM request from models
        # This extracts only necessary fields and avoids sending heavy objects over event bus
        llm_request = llm_conversation_request_from_models(
            user_message=saved_message,
            user_profile=user_profile
        )

        try:
            llm_response = await self.event_bus.request_with_timeout(
                LLM_CONVERSATION_PROCESS,
                llm_request.model_dump(),
                timeout=30.0,
                operation_name="LLM conversation processing"
            )
        except RuntimeError as e:
            logger.error(f"Failed to process LLM conversation: {e}")
            await self._send_error(
                typed_message,
                "Sorry, I'm having trouble processing your request. Please try again."
            )
            return

        if not llm_response:
            logger.debug("No LLM response produced; skipping send")
            return

        # Sanitize and save bot response
        safe_text = TelegramFormatter.sanitize_for_telegram(llm_response)
        await self._save_bot_message(saved_message.chat_id, safe_text)

        # Publish response
        response = ConversationResponseReady(chat_id=saved_message.chat_id, text=safe_text)
        await self.event_bus.publish(CONVERSATION_RESPONSE_READY, response.model_dump())

    async def _save_bot_message(self, chat_id: int, text: str) -> None:
        """Save bot's response message to database (non-critical operation).

        Args:
            chat_id: The chat ID
            text: The bot's response text
        """
        synthetic_message_id = -int(time.time() * 1000000)
        bot_message_req = DBMessageSaveRequest(
            message_id=synthetic_message_id,
            chat_id=chat_id,
            from_user_id=0,
            date=datetime.now(timezone.utc),
            text=text,
            is_bot_message=True
        )

        try:
            await self.event_bus.request_with_timeout(
                DB_MESSAGE_SAVE,
                bot_message_req.model_dump(),
                timeout=self.config.spire.db_request_timeout,
                operation_name="Bot message save"
            )
        except RuntimeError as e:
            logger.error(f"Failed to save bot response (non-critical): {e}")

    async def _handle_command(self, message: TelegramMessageReceived, user_profile: Any) -> None:
        """
        Handle Telegram commands like /start, /timezone, /calendar, /help.

        Args:
            message: The typed Telegram message
            user_profile: User profile data
        """
        try:
            command = message.text.lower().split()[0] if message.text else ""

            if command == '/start':
                await self._handle_start_command(message, user_profile)
            elif command == '/timezone':
                await self._handle_timezone_command(message, user_profile)
            elif command == '/calendar':
                await self._handle_calendar_command(message, user_profile)
            elif command == '/help':
                await self._handle_help_command(message, user_profile)
            else:
                await self._handle_unknown_command(message, user_profile)
        except Exception as e:
            logger.error(f"Error handling command {message.text}: {e}", exc_info=True)
            await self._send_error(message, "Sorry, I couldn't process that command. Please try again.")

    async def _handle_start_command(self, message: TelegramMessageReceived, user_profile: Any) -> None:
        """Handle /start command - show welcome message for new users or start message for existing users."""
        try:
            if not user_profile.has_timezone_set:
                # New user - show welcome message with timezone setup
                response = ConversationResponseReady(chat_id=message.chat_id, text=Messages.WELCOME_NEW_USER)
                await self.event_bus.publish(
                    CONVERSATION_RESPONSE_READY,
                    response.model_dump(),
                )
                await self._handle_timezone_setup_required(message)
                logger.info(f"Sent welcome message and timezone setup to new user {user_profile.user_id}")
            else:
                # Existing user - show start message
                response = ConversationResponseReady(chat_id=message.chat_id, text=Messages.START_COMMAND)
                await self.event_bus.publish(
                    CONVERSATION_RESPONSE_READY,
                    response.model_dump(),
                )
                logger.info(f"Sent start message to existing user {user_profile.user_id}")
        except Exception as e:
            logger.error(f"Error handling /start command: {e}", exc_info=True)
            await self._send_error(message)

    async def _handle_timezone_command(self, message: TelegramMessageReceived, user_profile: Any) -> None:
        """Handle /timezone command - show timezone selection."""
        try:
            response = ConversationResponseReady(
                chat_id=message.chat_id,
                text=Messages.TIMEZONE_COMMAND_RESPONSE,
                reply_markup=Keyboards.timezone_selection_compact()
            )
            await self.event_bus.publish(
                CONVERSATION_RESPONSE_READY,
                response.model_dump(),
            )
            logger.info(f"Started timezone selection for user {user_profile.user_id}")
        except Exception as e:
            logger.error(f"Error handling /timezone command: {e}", exc_info=True)
            await self._send_error(message)

    async def _handle_calendar_command(self, message: TelegramMessageReceived, user_profile: Any) -> None:
        """Handle /calendar command - show Google Calendar setup or status."""
        try:
            if not user_profile.has_timezone_set:
                # User needs timezone first
                response = ConversationResponseReady(
                    chat_id=message.chat_id,
                    text="🌍 Please set up your timezone first before connecting Google Calendar\\.\n\nUse /timezone to set your timezone\\.",
                    reply_markup=Keyboards.timezone_selection_compact()
                )
                await self.event_bus.publish(
                    CONVERSATION_RESPONSE_READY,
                    response.model_dump(),
                )
                logger.info(f"Requested timezone setup before calendar for user {user_profile.user_id}")
            else:
                # Show Google Calendar setup
                await self._handle_google_calendar_setup_required(message)
        except Exception as e:
            logger.error(f"Error handling /calendar command: {e}", exc_info=True)
            await self._send_error(message)

    async def _handle_help_command(self, message: TelegramMessageReceived, user_profile: Any) -> None:
        """Handle /help command - show help message."""
        try:
            response = ConversationResponseReady(chat_id=message.chat_id, text=Messages.HELP_MESSAGE)
            await self.event_bus.publish(
                CONVERSATION_RESPONSE_READY,
                response.model_dump(),
            )
            logger.info(f"Sent help message to user {user_profile.user_id}")
        except Exception as e:
            logger.error(f"Error handling /help command: {e}", exc_info=True)
            await self._send_error(message)

    async def _handle_unknown_command(self, message: TelegramMessageReceived, user_profile: Any) -> None:
        """Handle unknown commands."""
        try:
            response = ConversationResponseReady(chat_id=message.chat_id, text=Messages.UNKNOWN_COMMAND)
            await self.event_bus.publish(
                CONVERSATION_RESPONSE_READY,
                response.model_dump(),
            )
            logger.info(f"Sent unknown command message to user {user_profile.user_id}")
        except Exception as e:
            logger.error(f"Error handling unknown command: {e}", exc_info=True)
            await self._send_error(message)

    async def _send_error(
        self,
        message: TelegramMessageReceived,
        error_text: str = "Sorry, I hit an error. Please try again."
    ) -> None:
        """Send an error message to the user.

        Args:
            message: The validated Telegram message (guaranteed to have chat_id)
            error_text: Custom error message to send (default: generic error)
        """
        try:
            response = ConversationResponseReady(chat_id=message.chat_id, text=error_text)
            await self.event_bus.publish(
                CONVERSATION_RESPONSE_READY,
                response.model_dump(),
            )
        except Exception as e:
            # Best effort - log but don't raise
            logger.error(f"Failed to send error message to user: {e}")

    async def _handle_timezone_setup_required(self, message: TelegramMessageReceived) -> None:
        """
        Handle case where user needs timezone setup.
        Sends timezone selection prompt with keyboard.

        Args:
            message: The typed Telegram message
        """
        try:
            # Send timezone request with keyboard
            response = ConversationResponseReady(
                chat_id=message.chat_id,
                text=Messages.TIMEZONE_REQUEST,
                reply_markup=Keyboards.timezone_selection_compact()
            )
            await self.event_bus.publish(
                CONVERSATION_RESPONSE_READY,
                response.model_dump(),
            )
            logger.info(f"Requested timezone setup for user {message.user_id}")
        except Exception as e:
            logger.error(f"Failed to send timezone setup request: {e}", exc_info=True)
            await self._send_error(message, "Sorry, I couldn't start the timezone setup. Please try again.")

    async def _handle_google_calendar_setup_required(self, message: TelegramMessageReceived) -> None:
        """
        Handle case where user needs Google Calendar setup.
        Sends Google Calendar connection prompt with keyboard.

        Args:
            message: The typed Telegram message
        """
        try:
            # Send Google Calendar setup request with keyboard
            response = ConversationResponseReady(
                chat_id=message.chat_id,
                text=Messages.GOOGLE_CALENDAR_SETUP_REQUEST_REQUIRED,
                reply_markup=Keyboards.google_calendar_setup()
            )
            await self.event_bus.publish(
                CONVERSATION_RESPONSE_READY,
                response.model_dump(),
            )
            logger.info(f"Requested Google Calendar setup for user {message.user_id}")
        except Exception as e:
            logger.error(f"Failed to send Google Calendar setup request: {e}", exc_info=True)
            await self._send_error(message, "Sorry, I couldn't start the calendar setup. Please try again.")

