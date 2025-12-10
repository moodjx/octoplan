"""TelegramSpire: Handles both ingress (webhook) and egress (send responses).

- Builds its own FastAPI app and aiogram Bot/Dispatcher
- Publishes incoming messages to the EventBus
- Handles callback queries directly (timezone, OAuth buttons)
- Subscribes to response events and sends via Bot
- Uses current webhook path from config
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, Dict

from fastapi import FastAPI, Request, HTTPException
from aiogram import Bot, Dispatcher, Router, types
from aiogram.types import Update

from app.spire.base import Spire
from app.spire.events import (
    TELEGRAM_MESSAGE_RECEIVED,
    CONVERSATION_RESPONSE_READY,
    DB_USER_GET_PROFILE,
    DB_USER_UPDATE_TIMEZONE,
    DB_USER_NEEDS_CALENDAR_SETUP,
    OAUTH_INITIATE,
    OAUTH_REVOKE,
    Message,
    telegram_message_from_aiogram,
    DBUserGetProfileRequest,
    DBUserUpdateTimezoneRequest,
)
from app.utils.logger import get_logger
from app.spire.telegram import Messages, CallbackData, Keyboards
from app.utils import TimezoneUtils
from app.utils.telegram_message_sender import TelegramMessageSender

logger = get_logger(__name__)


class TelegramSpire(Spire):
    """Telegram integration spire handling both ingress and egress communication.

    This spire manages the complete Telegram integration lifecycle:

    Ingress (receiving from Telegram):
    - Builds a FastAPI app to receive webhook updates from Telegram
    - Uses aiogram Bot and Dispatcher to process incoming messages and callbacks
    - Publishes text messages to EventBus for ConversationSpire to process
    - Handles callback queries directly (timezone selection, OAuth buttons)

    Egress (sending to Telegram):
    - Subscribes to CONVERSATION_RESPONSE_READY events
    - Sends responses back to users via the Bot API

    Architecture:
    - Owns its own FastAPI app (registered with Runtime via set_http_app)
    - Communicates with DBSpire via EventBus (no direct service dependencies)
    - Uses current webhook path from config (supports dynamic webhook URLs)
    """

    def __init__(self) -> None:
        """Initialize TelegramSpire with empty component references.

        Components are created during on_start() to ensure config is available.
        """
        self._bot: Bot | None = None  # aiogram Bot for sending messages
        self._dp: Dispatcher | None = None  # aiogram Dispatcher for routing updates
        self._app: FastAPI | None = None  # FastAPI app for webhook endpoint

    async def on_start(self) -> None:
        """Initialize TelegramSpire components and set up webhook.

        This method performs the following initialization steps:
        1. Create aiogram Bot and Dispatcher for handling Telegram updates
        2. Configure message routers for text messages and callback queries
        3. Build FastAPI app with webhook endpoint for receiving Telegram updates
        4. Subscribe to response events from ConversationSpire
        5. Register the webhook with Telegram servers
        """
        cfg = self.config
        assert cfg is not None, "Runtime config not available"

        # Create aiogram components for interacting with Telegram Bot API
        self._bot = Bot(token=cfg.bot.token)
        self._dp = Dispatcher()

        # Create and configure routers for handling different types of updates
        message_router = self._create_message_router()
        self._dp.include_router(message_router)

        # Build FastAPI app to receive webhook updates from Telegram
        app = FastAPI(title="OctoPlan Telegram Webhook", version="1.0.0")
        webhook_path = cfg.bot.webhook_path

        @app.post(webhook_path)
        async def webhook_handler(request: Request) -> Dict[str, Any]:
            """Receive and process incoming updates from Telegram webhook."""
            try:
                update_data = await request.json()
                update = Update(**update_data)
                assert self._bot and self._dp
                # Feed the update to aiogram's dispatcher for routing
                await self._dp.feed_update(self._bot, update)
                return {"status": "ok"}
            except Exception as e:
                logger.error(f"Webhook error: {e}", exc_info=True)
                raise HTTPException(status_code=400, detail={"error": "invalid_update", "message": str(e)})

        @app.get("/health")
        async def health() -> Dict[str, str]:
            """Health check endpoint for monitoring."""
            return {"status": "ok"}

        self._app = app
        # Register this FastAPI app with Runtime so it can be served
        self.runtime.set_http_app(app)

        # Subscribe to egress events - when ConversationSpire has a response ready,
        # this handler will send it back to the user via Telegram
        self.event_bus.subscribe(CONVERSATION_RESPONSE_READY, self._on_response)

        # Register webhook with Telegram servers
        # This tells Telegram where to send updates (messages, callbacks, etc.)
        try:
            full_webhook_url = cfg.bot.full_webhook_url
            await self._bot.set_webhook(full_webhook_url)
            logger.info(f"Telegram webhook set to: {full_webhook_url}")
        except Exception as e:
            logger.error(f"Failed to set Telegram webhook: {e}", exc_info=True)
            raise

    async def on_stop(self) -> None:
        """Cleanup resources when the spire is stopping.

        Closes the aiogram Bot session to ensure proper cleanup of HTTP connections.
        """
        try:
            if self._bot:
                await self._bot.session.close()
        except Exception as e:
            logger.warning(f"Error closing bot session: {e}")

    async def _on_response(self, _: str, message: Message) -> None:
        """Handle outgoing responses from ConversationSpire.

        This method is subscribed to CONVERSATION_RESPONSE_READY events and sends
        the response back to the user via Telegram. The message can be either:
        - A dict with chat_id, text, and optional reply_markup
        - A JSON string with the same structure

        Args:
            _: Event name (unused, required by EventBus signature)
            message: Response message containing chat_id, text, and optional keyboard
        """
        try:
            assert self._bot is not None, "Bot not initialized"

            # Parse message payload - support both dict and JSON string formats
            if isinstance(message, dict):
                chat_id = message.get("chat_id")
                text = message.get("text")
                reply_markup = message.get("reply_markup")
            else:
                # String payload expected to be JSON
                payload = json.loads(message)
                chat_id = payload.get("chat_id")
                text = payload.get("text")
                reply_markup = payload.get("reply_markup")

            # Validate required fields and send message
            if chat_id and text:
                await self._bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    reply_markup=reply_markup
                )
            else:
                logger.warning("Response event missing chat_id or text")
        except Exception as e:
            logger.error(f"Failed to send response: {e}", exc_info=True)

    async def _handle_text_message(self, message: types.Message) -> None:
        """Handle incoming text messages from Telegram.

        Converts the aiogram Message to a typed TelegramMessageReceived event
        and publishes it to the EventBus for CalendarAgentSpire to process.

        Args:
            message: The incoming Telegram message
        """
        try:
            # Convert to typed event message
            try:
                typed_message = telegram_message_from_aiogram(message)
                await self.event_bus.publish(TELEGRAM_MESSAGE_RECEIVED, typed_message.model_dump())
            except ValueError as e:
                logger.warning(f"Failed to convert Telegram message to typed format: {e}")
        except Exception as e:
            logger.error(f"Error publishing incoming message: {e}", exc_info=True)

    async def _handle_callback_query_wrapper(self, callback_query: types.CallbackQuery) -> None:
        """Wrapper for handling callback queries with error handling.

        This wrapper catches exceptions from the main callback handler and ensures
        the user always gets feedback, even if something goes wrong.

        Args:
            callback_query: The callback query from an inline keyboard button
        """
        try:
            await self._handle_callback_query(callback_query)
        except Exception as e:
            logger.error(f"Error handling callback query: {e}", exc_info=True)

    def _create_message_router(self) -> Router:
        """Create and configure the aiogram router for handling incoming Telegram updates.

        This router handles two types of updates:
        1. Text messages - published to EventBus for ConversationSpire to process
        2. Callback queries - handled directly for timezone/OAuth interactions
        """
        router = Router(name="telegram_message_router")

        # Register handler for text messages (commands and regular messages)
        @router.message(lambda m: m.text is not None)
        async def handle_text_message(message: types.Message) -> None:
            await self._handle_text_message(message)

        # Register handler for callback queries (button clicks from inline keyboards)
        @router.callback_query()
        async def handle_callback_query(callback_query: types.CallbackQuery) -> None:
            await self._handle_callback_query_wrapper(callback_query)

        return router

    async def _handle_callback_query(self, callback_query: types.CallbackQuery) -> None:
        """Route callback queries to appropriate handlers based on callback data prefix.

        Callback queries are triggered when users click inline keyboard buttons.
        This method acts as a router, dispatching to specialized handlers based on
        the callback data prefix (e.g., "tz:" for timezone, "gcal:" for Google Calendar).

        Args:
            callback_query: The callback query containing user interaction data
        """
        try:
            callback_data = callback_query.data or ""
            user_id = callback_query.from_user.id

            logger.debug(f"Processing callback query from user {user_id}: {callback_data}")

            # Route to appropriate handler based on callback data prefix
            # All handlers communicate with DBSpire via EventBus (no direct service dependencies)
            if callback_data.startswith(CallbackData.TIMEZONE_PREFIX):
                await self._handle_timezone_callback(callback_query, callback_data)
            elif callback_data.startswith(CallbackData.GOOGLE_CALENDAR_PREFIX):
                await self._handle_google_calendar_callback(callback_query, callback_data)
            else:
                # Unknown callback data - inform user and log warning
                await TelegramMessageSender.answer_callback(callback_query, "Unknown action", show_alert=True)
                logger.warning(f"Unknown callback data: {callback_data}")

        except Exception as e:
            logger.error(f"Error in callback query handler: {e}", exc_info=True)
            try:
                # Always try to acknowledge the callback query, even on error
                await TelegramMessageSender.answer_callback(
                    callback_query, "An error occurred. Please try again.", show_alert=True
                )
            except Exception as reply_error:
                logger.error(f"Failed to answer callback query: {reply_error}", exc_info=True)

    async def _handle_timezone_callback(
        self, callback_query: types.CallbackQuery, callback_data: str
    ) -> None:
        """Handle timezone selection from inline keyboard.

        This method handles three types of timezone callbacks:
        1. "more_options" - Switch from compact to full timezone list
        2. "back_to_selection" - Switch from full to compact timezone list
        3. Actual timezone selection - Update user's timezone and trigger next setup step

        After successful timezone update, checks if Google Calendar setup is needed
        and prompts the user accordingly.

        Args:
            callback_query: The callback query from the timezone selection button
            callback_data: The callback data containing the timezone or action
        """
        user_id = callback_query.from_user.id

        # Parse the timezone from callback data (e.g., "tz:America/New_York")
        timezone = CallbackData.parse_timezone_callback(callback_data)

        # Handle navigation between compact and full timezone lists
        if timezone == "more_options":
            # User wants to see all timezones instead of just common ones
            await TelegramMessageSender.edit_message(
                callback_query,
                Messages.TIMEZONE_REQUEST,
                reply_markup=Keyboards.timezone_selection(),
                escape_content=False,
            )
            await TelegramMessageSender.answer_callback(callback_query)
            return

        if timezone == "back_to_selection":
            # User wants to go back to the compact list of common timezones
            await TelegramMessageSender.edit_message(
                callback_query,
                Messages.TIMEZONE_REQUEST,
                reply_markup=Keyboards.timezone_selection_compact(),
                escape_content=False,
            )
            await TelegramMessageSender.answer_callback(callback_query)
            return

        # User selected an actual timezone - update it in the database
        try:
            # Request DBSpire to update the user's timezone preference
            preferences = await self.event_bus.request(
                DB_USER_UPDATE_TIMEZONE,
                {"user_id": user_id, "timezone": timezone}
            )

            if not preferences:
                raise RuntimeError("Failed to update timezone")

            # Get human-readable display name for the timezone (e.g., "Eastern Time")
            display_name = TimezoneUtils.get_display_name_for_iana(timezone)

            # Format confirmation message with MarkdownV2 escaping
            confirmation_text = Messages.format_timezone_updated(display_name)

            # Update the message to show confirmation instead of the keyboard
            await TelegramMessageSender.edit_message(callback_query, confirmation_text, escape_content=False)

            # Show a popup notification to the user
            await TelegramMessageSender.answer_callback(callback_query, r"Timezone updated successfully\! ✅")

            logger.info(f"Updated timezone for user {user_id} to {timezone}")

            # Check if this user needs to set up Google Calendar next
            # This is part of the onboarding flow: timezone → calendar → ready to use
            needs_calendar_setup = await self.event_bus.request(
                DB_USER_NEEDS_CALENDAR_SETUP,
                {"user_id": user_id}
            )

            if needs_calendar_setup:
                # Send Google Calendar setup prompt as the next onboarding step
                await asyncio.sleep(1)  # Brief delay for better UX (let user see confirmation first)
                await TelegramMessageSender.send_message(
                    callback_query,
                    Messages.GOOGLE_CALENDAR_SETUP_REQUEST,
                    reply_markup=Keyboards.google_calendar_setup(),
                    escape_content=False,
                )
                logger.info(f"Sent Google Calendar setup prompt to user {user_id}")

        except Exception as e:
            logger.error(f"Error updating timezone for user {user_id}: {e}", exc_info=True)

            try:
                # Inform user that timezone update failed
                await TelegramMessageSender.edit_message(
                    callback_query, Messages.TIMEZONE_UPDATE_ERROR, escape_content=False
                )

                # Show error popup
                await TelegramMessageSender.answer_callback(
                    callback_query, "Failed to update timezone", show_alert=True
                )
            except Exception as reply_error:
                # Even error handling can fail - log it but don't crash
                logger.error(f"Failed to send timezone error message: {reply_error}", exc_info=True)

    async def _handle_google_calendar_callback(
        self, callback_query: types.CallbackQuery, callback_data: str
    ) -> None:
        """Route Google Calendar callbacks to appropriate handlers.

        Handles two main actions:
        1. "connect" - Initiate OAuth flow to connect Google Calendar
        2. "disconnect" - Revoke access and disconnect Google Calendar

        Args:
            callback_query: The callback query from the Google Calendar button
            callback_data: The callback data containing the action (e.g., "gcal:connect")
        """
        user_id = callback_query.from_user.id

        # Parse the action from callback data (e.g., "gcal:connect" → "connect")
        action = CallbackData.parse_google_calendar_callback(callback_data)

        try:
            # Route to specific handler based on action
            if action == "connect":
                await self._handle_google_calendar_connect(callback_query)
            elif action == "disconnect":
                await self._handle_google_calendar_disconnect(callback_query)
            else:
                # Unknown action - inform user and log warning
                await TelegramMessageSender.answer_callback(
                    callback_query, "Unknown Google Calendar action", show_alert=True
                )
                logger.warning(f"Unknown Google Calendar action: {action}")

        except Exception as e:
            logger.error(f"Error handling Google Calendar callback for user {user_id}: {e}", exc_info=True)
            try:
                # Try to inform user about the error
                if callback_query.message and hasattr(callback_query.message, "edit_text"):
                    await TelegramMessageSender.edit_message(
                        callback_query, Messages.GOOGLE_CALENDAR_CONNECTION_ERROR, escape_content=False
                    )
                await TelegramMessageSender.answer_callback(
                    callback_query, "Failed to process Google Calendar action", show_alert=True
                )
            except Exception as reply_error:
                # Even error handling can fail - log it but don't crash
                logger.error(f"Failed to send Google Calendar error message: {reply_error}", exc_info=True)

    async def _handle_google_calendar_connect(
        self, callback_query: types.CallbackQuery
    ) -> None:
        """Initiate Google Calendar OAuth connection flow.

        This method:
        1. Checks if the user already has Google Calendar connected
        2. If not, initiates OAuth flow via DBSpire and sends authorization URL
        3. User will click the URL, authorize, and be redirected back to complete setup

        Args:
            callback_query: The callback query from the "Connect" button
        """
        user_id = callback_query.from_user.id

        try:
            # First check if user already has Google Calendar connected
            user_profile = await self.event_bus.request(
                DB_USER_GET_PROFILE,
                {"user_id": user_id}
            )
            if user_profile and user_profile.has_google_calendar:
                # Already connected - inform user and exit
                if callback_query.message and hasattr(callback_query.message, "edit_text"):
                    await TelegramMessageSender.edit_message(
                        callback_query, Messages.GOOGLE_CALENDAR_ALREADY_CONNECTED, escape_content=False
                    )
                await TelegramMessageSender.answer_callback(
                    callback_query, "Google Calendar already connected! ✅"
                )
                return

            # Not connected yet - initiate OAuth flow via CalendarAPISpire
            # This creates a state token and generates the Google authorization URL
            auth_url = await self.event_bus.request(
                OAUTH_INITIATE,
                {"user_id": user_id}
            )

            if auth_url:
                # Send OAuth instructions with the authorization URL
                instructions = Messages.format_google_calendar_oauth_instructions(auth_url)
                if callback_query.message and hasattr(callback_query.message, "edit_text"):
                    await TelegramMessageSender.edit_message(callback_query, instructions, escape_content=False)
                await TelegramMessageSender.answer_callback(
                    callback_query, "Follow the instructions to connect Google Calendar"
                )
                logger.info(f"Sent OAuth instructions to user {user_id}")
            else:
                # Failed to generate OAuth URL - inform user
                if callback_query.message and hasattr(callback_query.message, "edit_text"):
                    await TelegramMessageSender.edit_message(
                        callback_query, Messages.GOOGLE_CALENDAR_CONNECTION_ERROR, escape_content=False
                    )
                await TelegramMessageSender.answer_callback(
                    callback_query, "Failed to initiate Google Calendar connection", show_alert=True
                )

        except Exception as e:
            logger.error(f"Error initiating Google Calendar connection for user {user_id}: {e}", exc_info=True)
            raise

    async def _handle_google_calendar_disconnect(
        self, callback_query: types.CallbackQuery
    ) -> None:
        """Revoke Google Calendar access and disconnect.

        This method:
        1. Requests DBSpire to revoke the OAuth tokens
        2. Informs the user of successful disconnection
        3. Provides instructions on how to reconnect if needed

        Args:
            callback_query: The callback query from the "Disconnect" button
        """
        user_id = callback_query.from_user.id

        try:
            # Request CalendarAPISpire to revoke OAuth tokens and clear calendar credentials
            success = await self.event_bus.request(
                OAUTH_REVOKE,
                {"user_id": user_id}
            )

            if success:
                # Successfully disconnected - inform user
                disconnect_message = (
                    "🔓 *Google Calendar Disconnected*\n\n"
                    "Your Google Calendar has been disconnected successfully\\. "
                    "I can no longer access your calendar events\\.\n\n"
                    "You can reconnect anytime using the /calendar command\\."
                )
                if callback_query.message and hasattr(callback_query.message, "edit_text"):
                    await TelegramMessageSender.edit_message(
                        callback_query, disconnect_message, escape_content=False
                    )
                await TelegramMessageSender.answer_callback(
                    callback_query, "Google Calendar disconnected successfully"
                )
                logger.info(f"Disconnected Google Calendar for user {user_id}")
            else:
                # No connection found to disconnect - inform user
                if callback_query.message and hasattr(callback_query.message, "edit_text"):
                    await TelegramMessageSender.edit_message(
                        callback_query,
                        "❌ No Google Calendar connection found to disconnect\\.",
                        escape_content=False,
                    )
                await TelegramMessageSender.answer_callback(callback_query, "No Google Calendar connection found")

        except Exception as e:
            logger.error(f"Error disconnecting Google Calendar for user {user_id}: {e}", exc_info=True)
            raise

