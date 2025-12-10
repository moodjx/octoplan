"""CalendarAPISpire: OAuth flow and calendar operations over EventBus.

- Registers HTTP callback route for Google OAuth
- Subscribes to OAuth and calendar topics
- Uses GoogleCalendarOAuthService from runtime services
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import Request
from fastapi.responses import HTMLResponse

from app.spire.base import Spire
from app.spire.events import (
    OAUTH_START,
    OAUTH_CALLBACK,
    OAUTH_VALIDATE_TOKEN,
    OAUTH_INITIATE,
    OAUTH_REVOKE,
    CALENDAR_EVENT_CREATE,
    CALENDAR_EVENT_UPDATE,
    CALENDAR_EVENT_DELETE,
    CONVERSATION_RESPONSE_READY,
    Message,
)
from app.utils.logger import get_logger
from app.services.google_calendar_service import GoogleCalendarOAuthService

logger = get_logger(__name__)


class CalendarAPISpire(Spire):
    def __init__(self) -> None:
        self._oauth_service: Optional[GoogleCalendarOAuthService] = None

    async def on_start(self) -> None:
        # Ensure OAuth service is available and registered at Spire level
        try:
            self._oauth_service = self.runtime.service("google_calendar_oauth_service")
        except KeyError:
            # Build from repository created by DBSpire
            try:
                gcal_repo = self.runtime.service("google_calendar_credentials_repository")
                oauth_service = GoogleCalendarOAuthService(gcal_repo, self.config)
                await oauth_service.initialize()
                self.runtime.register_service("google_calendar_oauth_service", oauth_service)
                self._oauth_service = oauth_service
                logger.info("CalendarAPISpire initialized and registered google_calendar_oauth_service")
            except Exception as e:
                logger.error(f"Failed to initialize OAuth service in CalendarAPISpire: {e}")
                # Continue; routes will still register, but events may fail until repo available
        # Fallback: if set by another spire between try/except, resolve now
        if self._oauth_service is None:
            try:
                self._oauth_service = self.runtime.service("google_calendar_oauth_service")
            except Exception:
                pass

        # Register HTTP callback route on existing FastAPI app
        app = self.runtime.app
        if app is None:
            logger.warning("No FastAPI app found in runtime; OAuth callback route not registered")
        else:
            app.add_api_route("/oauth/google/callback", self._oauth_callback_http, methods=["GET"], response_class=HTMLResponse)
            logger.info("Registered /oauth/google/callback route")

        # Subscribe to EventBus topics
        self.event_bus.subscribe(OAUTH_START, self._on_oauth_start)
        self.event_bus.subscribe(OAUTH_CALLBACK, self._on_oauth_callback_event)
        self.event_bus.subscribe(OAUTH_VALIDATE_TOKEN, self._on_validate_token)
        self.event_bus.subscribe(OAUTH_INITIATE, self._on_initiate_oauth)
        self.event_bus.subscribe(OAUTH_REVOKE, self._on_revoke_oauth)
        self.event_bus.subscribe(CALENDAR_EVENT_CREATE, self._on_calendar_create)
        self.event_bus.subscribe(CALENDAR_EVENT_UPDATE, self._on_calendar_update)
        self.event_bus.subscribe(CALENDAR_EVENT_DELETE, self._on_calendar_delete)

    # --- HTTP route handlers ---
    async def _oauth_callback_http(self, request: Request) -> HTMLResponse:
        try:
            params = dict(request.query_params)
            code = params.get("code")
            state = params.get("state")
            if not code:
                return HTMLResponse(content=self._html_page("Missing authorization code", success=False), status_code=400)

            oauth_service = self._oauth_service
            if oauth_service is None:
                logger.error("OAuth service not initialized; cannot handle callback")
                return HTMLResponse(content=self._html_page("OAuth service not available.", success=False), status_code=503)

            user_id: Optional[int] = oauth_service.get_user_id_from_state(state) if state else None

            if not user_id:
                logger.warning("OAuth callback received without resolvable user_id from state")
                # Best-effort: cannot notify via Telegram without chat_id; return HTML only
                success = await oauth_service.handle_oauth_callback(user_id=0, authorization_code=code, state=state)  # user_id unused if state mismatched
                return HTMLResponse(content=self._html_page("OAuth callback processed. If you initiated this flow, you can close this page.", success=success), status_code=200 if success else 400)

            success = await oauth_service.handle_oauth_callback(user_id=user_id, authorization_code=code, state=state)

            # Notify user in Telegram DM (chat_id equals user_id for private chats)
            text = "✅ Google Calendar connected successfully!" if success else "❌ Failed to connect Google Calendar. Please try again."
            await self.event_bus.publish(CONVERSATION_RESPONSE_READY, {"chat_id": user_id, "text": text})

            return HTMLResponse(content=self._html_page(text, success=success), status_code=200 if success else 400)
        except Exception as e:
            logger.error(f"OAuth callback error: {e}", exc_info=True)
            return HTMLResponse(content=self._html_page("Unexpected error during OAuth callback.", success=False), status_code=500)

    # --- Event handlers ---
    async def _on_oauth_start(self, _: str, message: Message) -> None:
        try:
            payload: Dict[str, Any] = message if isinstance(message, dict) else {}
            user_id = payload.get("user_id")
            chat_id = payload.get("chat_id", user_id)  # fallback for DM
            if not user_id:
                logger.warning("OAUTH_START missing user_id")
                return
            oauth_service = self._oauth_service
            if oauth_service is None:
                logger.error("OAuth service not initialized; cannot start OAuth flow")
                return
            url = await oauth_service.get_authorization_url(user_id)
            reply = "Connect your Google Calendar: " + url
            if chat_id:
                await self.event_bus.publish(CONVERSATION_RESPONSE_READY, {"chat_id": chat_id, "text": reply})
        except Exception as e:
            logger.error(f"Error handling OAUTH_START: {e}", exc_info=True)

    async def _on_oauth_callback_event(self, _: str, message: Message) -> None:
        try:
            payload: Dict[str, Any] = message if isinstance(message, dict) else {}
            code = payload.get("code")
            state = payload.get("state")
            oauth_service = self._oauth_service
            if oauth_service is None:
                logger.error("OAuth service not initialized; cannot handle OAuth callback event")
                return
            user_id = payload.get("user_id") or (oauth_service.get_user_id_from_state(state) if state else None)
            chat_id = payload.get("chat_id", user_id)
            if not code or not user_id:
                logger.warning("OAUTH_CALLBACK event missing code or user_id/state")
                return
            success = await oauth_service.handle_oauth_callback(user_id=user_id, authorization_code=code, state=state)
            text = "✅ Google Calendar connected successfully!" if success else "❌ Failed to connect Google Calendar. Please try again."
            if chat_id:
                await self.event_bus.publish(CONVERSATION_RESPONSE_READY, {"chat_id": chat_id, "text": text})
        except Exception as e:
            logger.error(f"Error handling OAUTH_CALLBACK event: {e}", exc_info=True)

    async def _on_validate_token(self, _: str, message: Message) -> Optional[Any]:
        """
        Validate and refresh OAuth token if needed.

        Message format: {"user_id": int}
        Returns: GoogleCalendarCredentials if valid, None otherwise
        """
        try:
            user_id = message.get("user_id") if isinstance(message, dict) else None
            if not user_id:
                logger.warning("OAUTH_VALIDATE_TOKEN missing user_id")
                return None

            oauth_service = self._oauth_service
            if oauth_service is None:
                logger.error("OAuth service not initialized; cannot validate token")
                return None

            # Use OAuth service to validate and refresh token
            credentials = await oauth_service.get_user_credentials(user_id)
            if credentials:
                logger.info(f"Token validated successfully for user {user_id}")
            else:
                logger.warning(f"Token validation failed for user {user_id}")

            return credentials
        except Exception as e:
            logger.error(f"Error validating token: {e}", exc_info=True)
            return None

    async def _on_initiate_oauth(self, _: str, message: Message) -> Optional[str]:
        """
        Initiate Google Calendar OAuth flow for user.

        Message format: {"user_id": int}
        Returns: OAuth authorization URL or None
        """
        try:
            user_id = message.get("user_id") if isinstance(message, dict) else None
            if not user_id:
                logger.warning("OAUTH_INITIATE missing user_id")
                return None

            oauth_service = self._oauth_service
            if oauth_service is None:
                logger.error("OAuth service not initialized; cannot initiate OAuth flow")
                return None

            auth_url = await oauth_service.get_authorization_url(user_id)
            logger.info(f"Generated OAuth authorization URL for user {user_id}")
            return auth_url
        except Exception as e:
            logger.error(f"Failed to initiate OAuth: {e}", exc_info=True)
            return None

    async def _on_revoke_oauth(self, _: str, message: Message) -> bool:
        """
        Revoke user's Google Calendar access.

        Message format: {"user_id": int}
        Returns: True if revocation was successful
        """
        try:
            user_id = message.get("user_id") if isinstance(message, dict) else None
            if not user_id:
                logger.warning("OAUTH_REVOKE missing user_id")
                return False

            oauth_service = self._oauth_service
            if oauth_service is None:
                logger.error("OAuth service not initialized; cannot revoke OAuth")
                return False

            success = await oauth_service.revoke_user_access(user_id)

            if success:
                # Update user's Google Calendar connection status via DBSpire
                try:
                    user_repo = self.runtime.service("user_repository")
                    user = await user_repo.find_by_telegram_id(user_id)
                    if user:
                        from datetime import datetime, timezone as dt_timezone
                        user.google_calendar_connected = False
                        user.updated_at = datetime.now(dt_timezone.utc)
                        await user_repo.create_or_update_user(user)
                        logger.info(f"Updated Google Calendar connection status for user {user_id}: False")
                except Exception as e:
                    logger.warning(f"Failed to update user connection status: {e}")

            return success
        except Exception as e:
            logger.error(f"Failed to revoke OAuth: {e}", exc_info=True)
            return False

    async def _on_calendar_create(self, _: str, message: Message) -> None:
        logger.info(f"CALENDAR_EVENT_CREATE received: {message}")
        await self._respond_not_implemented(message)

    async def _on_calendar_update(self, _: str, message: Message) -> None:
        logger.info(f"CALENDAR_EVENT_UPDATE received: {message}")
        await self._respond_not_implemented(message)

    async def _on_calendar_delete(self, _: str, message: Message) -> None:
        logger.info(f"CALENDAR_EVENT_DELETE received: {message}")
        await self._respond_not_implemented(message)

    async def _respond_not_implemented(self, message: Message) -> None:
        try:
            payload: Dict[str, Any] = message if isinstance(message, dict) else {}
            chat_id = payload.get("chat_id") or payload.get("user_id")
            if chat_id:
                await self.event_bus.publish(
                    CONVERSATION_RESPONSE_READY,
                    {"chat_id": chat_id, "text": "Calendar operations are not implemented yet."},
                )
        except Exception as e:
            logger.error(f"Failed to send not-implemented response: {e}")

    # --- Helpers ---
    def _html_page(self, message: str, success: bool) -> str:
        color = "#16a34a" if success else "#dc2626"
        return f"""
<!doctype html>
<html lang=\"en\">
  <head>
    <meta charset=\"utf-8\" />
    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
    <title>OctoPlan – Google Calendar OAuth</title>
    <style>
      body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 2rem; background: #0b1220; color: #e5e7eb; }}
      .card {{ max-width: 640px; margin: 4rem auto; background: #111827; border: 1px solid #1f2937; border-radius: 12px; padding: 2rem; }}
      h1 {{ margin: 0 0 1rem; font-size: 1.5rem; color: {color}; }}
      p {{ margin: 0; line-height: 1.6; }}
      a {{ color: #60a5fa; text-decoration: none; }}
      a:hover {{ text-decoration: underline; }}
    </style>
  </head>
  <body>
    <div class=\"card\">
      <h1>{'Success' if success else 'Something went wrong'}</h1>
      <p>{message}</p>
    </div>
  </body>
</html>
"""

