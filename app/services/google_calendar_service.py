"""
Google Calendar OAuth service for handling authentication flow and token management
"""

from app.utils.logger import get_logger
from typing import Optional, Protocol, Dict, Any
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode
import secrets
import aiohttp

from app.core.oauth.google_calendar_model import GoogleCalendarCredentials
from app.repositories.google_calendar_repository import GoogleCalendarCredentialsRepositoryProtocol
from app.utils.retry import light_db_retry
from app.utils.config import AppConfig

logger = get_logger(__name__)


class GoogleCalendarOAuthServiceProtocol(Protocol):
    """Protocol for Google Calendar OAuth service implementations"""

    async def initialize(self) -> None:
        """Initialize the OAuth service"""
        ...

    async def get_authorization_url(self, user_id: int) -> str:
        """Generate OAuth authorization URL for user"""
        ...

    async def handle_oauth_callback(self, user_id: int, authorization_code: str, state: Optional[str] = None) -> bool:
        """Handle OAuth callback and store credentials"""
        ...

    async def get_user_credentials(self, user_id: int) -> Optional[GoogleCalendarCredentials]:
        """Get user's Google Calendar credentials"""
        ...

    async def refresh_user_tokens(self, user_id: int) -> bool:
        """Refresh user's OAuth tokens"""
        ...

    async def revoke_user_access(self, user_id: int) -> bool:
        """Revoke user's Google Calendar access"""
        ...

    def get_user_id_from_state(self, state: str) -> Optional[int]:
        """Get user ID from OAuth state parameter"""
        ...

    @property
    def redirect_uri(self) -> str:
        """Get the configured redirect URI"""
        ...

    @property
    def client_id(self) -> str:
        """Get the configured client ID"""
        ...


class GoogleCalendarOAuthService:
    """
    Service for handling Google Calendar OAuth authentication flow

    SECURITY NOTE: This service handles sensitive OAuth credentials.
    All operations are logged for security auditing.
    """

    def __init__(self, credentials_repo: GoogleCalendarCredentialsRepositoryProtocol, config: AppConfig):
        """
        Initialize OAuth service

        Args:
            credentials_repo: Repository for credential storage
            config: Application configuration
        """
        self.credentials_repo = credentials_repo
        self.config = config
        self._initialized = False
        self._oauth_states: Dict[str, int] = {}  # state -> user_id mapping

        # OAuth configuration from environment
        self.client_id: str = getattr(config, 'mcp_calendar_service_account_oauth_client_id', '')
        self.client_secret: str = getattr(config, 'mcp_calendar_service_account_oauth_client_secret', '')

        # Build redirect URI from webhook URL
        webhook_url = getattr(config, 'bot_webhook_url', '')
        if webhook_url:
            # Remove trailing slash and add OAuth callback path
            self.redirect_uri = webhook_url.rstrip('/') + '/oauth/google/callback'
        else:
            # Fallback to OOB flow if webhook URL not configured
            self.redirect_uri = "urn:ietf:wg:oauth:2.0:oob"
            logger.warning("Webhook URL not configured, using OOB OAuth flow")

        self.scopes = ["https://www.googleapis.com/auth/calendar"]
        self.auth_uri = "https://accounts.google.com/o/oauth2/auth"
        self.token_uri = "https://oauth2.googleapis.com/token"

        logger.info(f"OAuth service configured with redirect URI: {self.redirect_uri}")

    async def initialize(self) -> None:
        """
        Initialize the OAuth service
        """
        try:
            # Validate OAuth configuration
            if not self.client_id or not self.client_secret:
                raise ValueError("Google OAuth client ID and secret must be configured")

            # Set client credentials in repository for model reconstruction
            self.credentials_repo.set_client_credentials(self.client_id, self.client_secret)

            self._initialized = True
            logger.info("Google Calendar OAuth service initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize Google Calendar OAuth service: {e}")
            raise

    async def _ensure_initialized(self) -> None:
        """Ensure the service is initialized and repository has client credentials."""
        if not self._initialized:
            await self.initialize()

    async def get_authorization_url(self, user_id: int) -> str:
        """
        Generate OAuth authorization URL for user

        Args:
            user_id: Telegram user ID

        Returns:
            OAuth authorization URL
        """
        await self._ensure_initialized()

        try:
            # Generate secure state parameter
            state = secrets.token_urlsafe(32)
            self._oauth_states[state] = user_id
            logger.info(f"Stored OAuth state {state} for user {user_id}. Total states: {len(self._oauth_states)}")

            # Build authorization URL
            params = {
                "client_id": self.client_id,
                "redirect_uri": self.redirect_uri,
                "scope": " ".join(self.scopes),
                "response_type": "code",
                "access_type": "offline",
                "prompt": "consent",
                "state": state
            }

            auth_url = f"{self.auth_uri}?{urlencode(params)}"

            logger.info(f"Generated OAuth authorization URL for user {user_id}")
            return auth_url

        except Exception as e:
            logger.error(f"Error generating authorization URL for user {user_id}: {e}", exc_info=True)
            raise

    async def handle_oauth_callback(self, user_id: int, authorization_code: str, state: Optional[str] = None) -> bool:
        """
        Handle OAuth callback and store credentials

        Args:
            user_id: Telegram user ID
            authorization_code: Authorization code from OAuth callback
            state: State parameter for CSRF protection

        Returns:
            True if credentials were stored successfully, False otherwise
        """
        await self._ensure_initialized()

        try:
            # Validate state parameter if provided
            if state and state in self._oauth_states:
                expected_user_id = self._oauth_states.pop(state)
                if expected_user_id != user_id:
                    logger.warning(f"State parameter mismatch for user {user_id}")
                    return False

            # Exchange authorization code for tokens
            token_data = await self._exchange_code_for_tokens(authorization_code)

            if not token_data:
                logger.error(f"Failed to exchange authorization code for tokens for user {user_id}")
                return False

            # Validate that we received a refresh_token (required for token refresh)
            if not token_data.get("refresh_token"):
                logger.error(f"No refresh_token received from Google OAuth for user {user_id}. "
                           "This may happen if user previously authorized. User should revoke access and re-authorize.")
                return False

            # Create credentials model
            credentials = GoogleCalendarCredentials.from_oauth_dict(user_id, token_data)

            # Store credentials
            await self.credentials_repo.create_or_update_credentials(credentials)

            logger.info(f"Successfully stored Google Calendar credentials for user {user_id}")
            return True

        except Exception as e:
            logger.error(f"Error handling OAuth callback for user {user_id}: {e}", exc_info=True)
            return False

    async def validate_access_token(self, access_token: str) -> bool:
        """
        Validate access token with Google's tokeninfo endpoint

        This performs a real API call to Google to verify the token is valid.
        This catches:
        - Revoked tokens
        - Invalid tokens
        - Tokens with wrong scopes
        - Any other credential issues

        Args:
            access_token: The access token to validate

        Returns:
            True if token is valid, False otherwise
        """
        try:
            tokeninfo_url = f"https://www.googleapis.com/oauth2/v3/tokeninfo?access_token={access_token}"

            async with aiohttp.ClientSession() as session:
                async with session.get(tokeninfo_url) as response:
                    if response.status == 200:
                        token_info = await response.json()

                        # Verify the token has the required scopes
                        token_scope = token_info.get("scope", "")
                        required_scope = "https://www.googleapis.com/auth/calendar"

                        if required_scope in token_scope:
                            logger.debug(f"Access token validated successfully")
                            return True
                        else:
                            logger.warning(f"Access token missing required scope: {required_scope}")
                            return False
                    else:
                        error_text = await response.text()
                        logger.warning(f"Token validation failed with status {response.status}: {error_text}")
                        return False

        except Exception as e:
            logger.error(f"Error validating access token: {e}", exc_info=True)
            return False

    @light_db_retry
    async def get_user_credentials(self, user_id: int) -> Optional[GoogleCalendarCredentials]:
        """
        Get user's Google Calendar credentials with automatic token refresh and validation

        This method:
        1. Checks if token is expired based on expiry time
        2. Validates token with Google's API to ensure it's actually valid
        3. Refreshes token if needed

        Args:
            user_id: Telegram user ID

        Returns:
            GoogleCalendarCredentials if available and valid, None otherwise
        """
        try:
            logger.info(f"Getting credentials for user {user_id}")
            await self._ensure_initialized()
            credentials = await self.credentials_repo._find_by_user_id(user_id)

            if not credentials:
                logger.debug(f"No Google Calendar credentials found for user {user_id}")
                return None

            # Check if token needs refresh based on expiry time
            if credentials.needs_refresh():
                logger.info(f"Token expired based on expiry time for user {user_id}, refreshing...")
                refresh_success = await self.refresh_user_tokens(user_id)

                if refresh_success:
                    # Reload credentials after refresh
                    credentials = await self.credentials_repo._find_by_user_id(user_id)
                else:
                    logger.warning(f"Failed to refresh tokens for user {user_id}")
                    return None

            # Validate token with Google's API to ensure it's actually valid
            # This catches revoked tokens, invalid credentials, etc.
            access_token = credentials.access_token.get_secret_value()
            is_valid = await self.validate_access_token(access_token)

            if not is_valid:
                logger.warning(f"Access token validation failed for user {user_id}, attempting refresh...")
                # Try to refresh the token
                refresh_success = await self.refresh_user_tokens(user_id)

                if refresh_success:
                    # Reload and re-validate credentials after refresh
                    refreshed_credentials = await self.credentials_repo._find_by_user_id(user_id)

                    if not refreshed_credentials:
                        logger.error(f"Failed to reload credentials after refresh for user {user_id}")
                        return None

                    access_token = refreshed_credentials.access_token.get_secret_value()
                    is_valid = await self.validate_access_token(access_token)

                    if not is_valid:
                        logger.error(f"Token still invalid after refresh for user {user_id}")
                        return None

                    credentials = refreshed_credentials
                else:
                    logger.error(f"Failed to refresh invalid token for user {user_id}")
                    return None

            # Update last_used timestamp since credentials are being actively used
            try:
                await self.credentials_repo.update_last_used(user_id)
            except Exception as e:
                # Non-critical error, log and continue
                logger.warning(f"Failed to update last_used timestamp for user {user_id}: {e}")

            return credentials

        except Exception as e:
            logger.error(f"Error getting credentials for user {user_id}: {e}", exc_info=True)
            return None

    @light_db_retry
    async def refresh_user_tokens(self, user_id: int) -> bool:
        """
        Refresh user's OAuth tokens using Google's token endpoint

        Args:
            user_id: Telegram user ID

        Returns:
            True if tokens were refreshed successfully, False otherwise
        """
        try:
            await self._ensure_initialized()
            credentials = await self.credentials_repo._find_by_user_id(user_id)

            if not credentials:
                logger.warning(f"No credentials found to refresh for user {user_id}")
                return False

            # Prepare refresh request
            refresh_data = {
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": credentials.refresh_token.get_secret_value(),
                "grant_type": "refresh_token"
            }

            headers = {
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json"
            }

            # Make refresh request to Google's token endpoint
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.token_uri,
                    data=refresh_data,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:

                    if response.status == 200:
                        token_response = await response.json()

                        # Update tokens in database
                        new_access_token = token_response.get("access_token")
                        new_refresh_token = token_response.get("refresh_token", credentials.refresh_token.get_secret_value())

                        # Calculate new expiry if provided
                        new_expiry = None
                        if "expires_in" in token_response:
                            expires_in_seconds = int(token_response["expires_in"])
                            new_expiry = datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds)

                        # Update credentials in database
                        await self.credentials_repo.update_tokens(
                            user_id=user_id,
                            access_token=new_access_token,
                            refresh_token=new_refresh_token,
                            expiry=new_expiry
                        )

                        logger.info(f"Successfully refreshed OAuth tokens for user {user_id}")
                        return True

                    else:
                        error_text = await response.text()
                        logger.error(f"Token refresh failed for user {user_id} with status {response.status}: {error_text}")
                        return False

        except Exception as e:
            logger.error(f"Error refreshing tokens for user {user_id}: {e}", exc_info=True)
            return False

    async def revoke_user_access(self, user_id: int) -> bool:
        """
        Revoke user's Google Calendar access

        Args:
            user_id: Telegram user ID

        Returns:
            True if access was revoked successfully, False otherwise
        """
        try:
            await self._ensure_initialized()
            # Deactivate credentials in database
            success = await self.credentials_repo.deactivate_credentials(user_id)

            if success:
                logger.info(f"Revoked Google Calendar access for user {user_id}")
            else:
                logger.debug(f"No active credentials to revoke for user {user_id}")

            return success

        except Exception as e:
            logger.error(f"Error revoking access for user {user_id}: {e}", exc_info=True)
            return False

    async def _exchange_code_for_tokens(self, authorization_code: str) -> Optional[Dict[str, Any]]:
        """
        Exchange authorization code for OAuth tokens using Google's token endpoint

        Args:
            authorization_code: Authorization code from OAuth callback

        Returns:
            Token data dictionary or None if exchange failed
        """
        try:

            # Prepare token exchange request
            token_request_data = {
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "code": authorization_code,
                "grant_type": "authorization_code",
                "redirect_uri": self.redirect_uri
            }

            headers = {
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json"
            }

            # Make request to Google's token endpoint
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.token_uri,
                    data=token_request_data,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:

                    if response.status == 200:
                        token_response = await response.json()

                        # Transform Google's response to our expected format (without client credentials)
                        token_data = {
                            "token": token_response.get("access_token"),
                            "refresh_token": token_response.get("refresh_token"),
                            "token_uri": self.token_uri,
                            "scopes": self.scopes,
                            "universe_domain": "googleapis.com"
                        }

                        # Handle token expiry
                        if "expires_in" in token_response:
                            from datetime import datetime, timezone, timedelta
                            expires_in_seconds = int(token_response["expires_in"])
                            expiry = datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds)
                            token_data["expiry"] = expiry.isoformat()

                        logger.info("Successfully exchanged authorization code for OAuth tokens")
                        return token_data

                    else:
                        error_text = await response.text()
                        logger.error(f"Token exchange failed with status {response.status}: {error_text}")
                        return None

        except Exception as e:
            logger.error(f"Error exchanging authorization code for tokens: {e}", exc_info=True)
            return None

    def get_user_id_from_state(self, state: str) -> Optional[int]:
        """
        Get user ID from OAuth state parameter

        Args:
            state: OAuth state parameter

        Returns:
            User ID if state is valid, None otherwise
        """
        user_id = self._oauth_states.get(state)
        logger.info(f"Looking up OAuth state {state}. Found user: {user_id}. Total states: {len(self._oauth_states)}")
        if user_id is None:
            logger.warning(f"Available states: {list(self._oauth_states.keys())}")
        return user_id
