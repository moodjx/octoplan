"""
Google Calendar OAuth credentials model for secure token storage
"""

import json
from pydantic import BaseModel, Field, SecretStr
from typing import Optional, List
from datetime import datetime, timezone


class GoogleCalendarCredentials(BaseModel):
    """
    Google Calendar OAuth credentials model for secure token storage
    
    SECURITY NOTE: These credentials should NEVER be passed to LLM context.
    They are only for MCP tool execution and API calls.
    """

    user_id: int = Field(..., description="Reference to the user ID")
    access_token: SecretStr = Field(..., description="OAuth access token (encrypted)")
    refresh_token: SecretStr = Field(..., description="OAuth refresh token (encrypted)")
    token_uri: str = Field(default="https://oauth2.googleapis.com/token", description="OAuth token endpoint")
    scopes: List[str] = Field(default_factory=lambda: ["https://www.googleapis.com/auth/calendar"], description="OAuth scopes")
    universe_domain: str = Field(default="googleapis.com", description="Google API universe domain")
    account: Optional[str] = Field(default=None, description="Associated Google account email")
    expiry: Optional[datetime] = Field(default=None, description="Token expiry time (UTC)")
    
    # Metadata fields
    is_active: bool = Field(default=True, description="Whether credentials are active")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), description="When credentials were created (UTC)")
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), description="When credentials were last updated (UTC)")
    last_used: Optional[datetime] = Field(default=None, description="When credentials were last used (UTC)")

    model_config = {
        "str_strip_whitespace": True,
        "validate_assignment": True,
    }

    def to_mongo_dict(self) -> dict:
        """
        Convert to MongoDB-safe dictionary with SecretStr values extracted

        SECURITY NOTE: Client credentials (client_id, client_secret) are never stored in database.
        They are application-level configuration from environment variables.

        Returns:
            Dictionary suitable for MongoDB storage (without client credentials)
        """
        data = self.model_dump()
        # Extract SecretStr values for MongoDB storage
        data["access_token"] = self.access_token.get_secret_value()
        data["refresh_token"] = self.refresh_token.get_secret_value()

        # Ensure client credentials are never stored in database
        data.pop("client_id", None)
        data.pop("client_secret", None)

        return data

    @classmethod
    def from_mongo_dict(cls, data: dict) -> "GoogleCalendarCredentials":
        """
        Create instance from MongoDB dictionary with SecretStr reconstruction

        Args:
            data: Dictionary from MongoDB

        Returns:
            GoogleCalendarCredentials instance
        """
        # Convert string values back to SecretStr
        if "access_token" in data and isinstance(data["access_token"], str):
            data["access_token"] = SecretStr(data["access_token"])
        if "refresh_token" in data and isinstance(data["refresh_token"], str):
            data["refresh_token"] = SecretStr(data["refresh_token"])

        return cls(**data)

    def is_expired(self) -> bool:
        """
        Check if the access token is expired

        Returns:
            True if token is expired, False otherwise
        """
        if not self.expiry:
            return False

        # Ensure both datetimes are timezone-aware for comparison
        current_time = datetime.now(timezone.utc)
        expiry_time = self.expiry

        # If expiry is naive (no timezone), assume it's UTC
        if expiry_time.tzinfo is None:
            expiry_time = expiry_time.replace(tzinfo=timezone.utc)

        return current_time >= expiry_time

    def needs_refresh(self, buffer_minutes: int = 5) -> bool:
        """
        Check if token needs refresh (considering buffer time)

        Args:
            buffer_minutes: Minutes before expiry to consider as needing refresh

        Returns:
            True if token needs refresh, False otherwise
        """
        if not self.expiry:
            return False
        from datetime import timedelta

        # Ensure both datetimes are timezone-aware for comparison
        buffer_time = datetime.now(timezone.utc) + timedelta(minutes=buffer_minutes)
        expiry_time = self.expiry

        # If expiry is naive (no timezone), assume it's UTC
        if expiry_time.tzinfo is None:
            expiry_time = expiry_time.replace(tzinfo=timezone.utc)

        return buffer_time >= expiry_time

    def to_oauth_dict(self, client_id: str, client_secret: str) -> dict:
        """
        Convert to dictionary format suitable for OAuth libraries

        SECURITY: Only call this in secure contexts for API calls

        Args:
            client_id: OAuth client ID from application config
            client_secret: OAuth client secret from application config

        Returns:
            Dictionary with OAuth credentials
        """
        return {
            "access_token": self.access_token.get_secret_value(),
            "refresh_token": self.refresh_token.get_secret_value(),
            "token_uri": self.token_uri,
            "client_id": client_id,
            "client_secret": client_secret,
            "scopes": self.scopes,
            "universe_domain": self.universe_domain,
            "account": self.account,
            "expiry": self.expiry.isoformat() if self.expiry else None
        }

    def to_mcp_oauth_str(self) -> str:
        """
        Convert to dictionary format suitable for MCP server OAuth

        SECURITY MODEL - Principle of Least Privilege:
        - Only sends access_token to MCP server (short-lived, limited scope)
        - NEVER sends refresh_token (long-lived, can generate new access tokens)
        - NEVER sends expiry (MCP doesn't need to know when token expires)
        - Token validation and refresh happens in main app BEFORE calling MCP server
        - This minimizes attack surface and follows OAuth best practices

        Why this is more secure:
        1. MCP server is a separate process (trust boundary)
        2. Refresh tokens should be kept as secure as possible
        3. If MCP server is compromised, attacker only gets short-lived access
        4. Main app maintains full control over token lifecycle
        5. MCP server doesn't need to know token expiry - we always send fresh tokens

        The main application validates token expiry and refreshes if needed
        BEFORE passing credentials to MCP server. See UserService.get_user_profile()
        for token validation logic.

        Returns:
            Stringified dictionary with ONLY access token for MCP (no refresh token, no expiry)
        """
        return json.dumps(
            {
                "type": "oauth",
                "credentials": {
                    "access_token": self.access_token.get_secret_value(),
                    "token_uri": self.token_uri,
                    "scopes": self.scopes
                    # NOTE: expiry is NOT included - MCP doesn't need to know when token expires
                    # NOTE: refresh_token is NOT included - only main app can refresh tokens
                }
            }
        )

    @classmethod
    def from_oauth_dict(cls, user_id: int, oauth_data: dict) -> "GoogleCalendarCredentials":
        """
        Create credentials from OAuth dictionary

        Args:
            user_id: User ID to associate with credentials
            oauth_data: OAuth data dictionary (without client credentials)

        Returns:
            GoogleCalendarCredentials instance
        """
        expiry = None
        if oauth_data.get("expiry"):
            if isinstance(oauth_data["expiry"], str):
                expiry = datetime.fromisoformat(oauth_data["expiry"].replace("Z", "+00:00"))
            elif isinstance(oauth_data["expiry"], datetime):
                expiry = oauth_data["expiry"]

        return cls(
            user_id=user_id,
            access_token=SecretStr(oauth_data["token"]),
            refresh_token=SecretStr(oauth_data["refresh_token"]),
            token_uri=oauth_data.get("token_uri", "https://oauth2.googleapis.com/token"),
            scopes=oauth_data.get("scopes", ["https://www.googleapis.com/auth/calendar"]),
            universe_domain=oauth_data.get("universe_domain", "googleapis.com"),
            account=oauth_data.get("account"),
            expiry=expiry
        )
