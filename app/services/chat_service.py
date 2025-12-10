"""
Chat service for handling chat session management and message history
"""

import logging
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone, timedelta
from pydantic import BaseModel, Field

from app.spire_modules.llm.gemini_client import GeminiClient

logger = logging.getLogger(__name__)


class ChatMessage(BaseModel):
    """
    Represents a message in a chat conversation
    """
    role: str  # "user" or "model"
    text: str
    timestamp: datetime
    function_calls: Optional[List[Dict[str, Any]]] = None
    tool_results: Optional[List[Dict[str, Any]]] = None


class ChatSession(BaseModel):
    """
    Represents a chat session with message history and Gemini chat persistence
    """
    user_id: int
    chat_id: int
    messages: List[ChatMessage] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    gemini_chat: Optional[Any] = None  # Store the actual Gemini chat object

    model_config = {
        "arbitrary_types_allowed": True,  # Allow storing the Gemini chat object
    }


class ChatService:
    """
    Service for handling chat session management and message history
    """

    def __init__(self, gemini_client: GeminiClient):
        """
        Initialize chat service

        Args:
            gemini_client: Gemini API client for chat operations
        """
        self.gemini_client = gemini_client
        self._chat_sessions: Dict[str, ChatSession] = {}  # In-memory storage for now
        self._initialized = False
        self._message_count = 0  # Counter for deterministic cleanup
        self._cleanup_interval = 10  # Clean up every 10 messages

    async def initialize(self) -> None:
        """Initialize the chat service"""
        try:
            await self.gemini_client.initialize()
            self._initialized = True
            logger.info("Chat service initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize chat service: {e}")
            raise

    def _get_session_key(self, user_id: int, chat_id: int) -> str:
        """Generate session key for chat storage"""
        return f"{user_id}:{chat_id}"

    def _is_session_expired(self, chat_session: ChatSession) -> bool:
        """
        Check if a chat session has expired

        Args:
            chat_session: Chat session to check

        Returns:
            True if session is expired, False otherwise
        """
        return datetime.now(timezone.utc) > chat_session.expires_at

    def _create_session_expiry(self, minutes: int = 10) -> datetime:
        """
        Create expiry time for a new session

        Args:
            minutes: Minutes from now when session should expire

        Returns:
            Expiry datetime
        """
        return datetime.now(timezone.utc) + timedelta(minutes=minutes)

    async def get_or_create_session(self, user_id: int, chat_id: int) -> ChatSession:
        """
        Get or create a chat session for the user and chat

        Args:
            user_id: User ID
            chat_id: Chat ID

        Returns:
            Chat session (existing or newly created)
        """
        if not self._initialized:
            await self.initialize()

        # Deterministic cleanup: clean up expired sessions every N messages
        self._message_count += 1
        if self._message_count % self._cleanup_interval == 0:
            self._cleanup_expired_sessions()

        session_key = self._get_session_key(user_id, chat_id)

        # Get or create chat session with expiration handling
        chat_session = self._chat_sessions.get(session_key)
        session_expired = chat_session and self._is_session_expired(chat_session)

        if not chat_session or session_expired:
            if session_expired:
                logger.info(f"Chat session expired for user {user_id}, creating new session")
                # Clean up expired session
                del self._chat_sessions[session_key]

            # Create new session with 10-minute expiry
            now = datetime.now(timezone.utc)
            chat_session = ChatSession(
                user_id=user_id,
                chat_id=chat_id,
                created_at=now,
                updated_at=now,
                expires_at=self._create_session_expiry(10)
            )
            self._chat_sessions[session_key] = chat_session
            logger.info(f"Created new chat session for user {user_id} (expires at {chat_session.expires_at})")
        else:
            # Extend existing session expiry on each access
            chat_session.expires_at = self._create_session_expiry(10)
            logger.debug(f"Extended chat session expiry for user {user_id} (expires at {chat_session.expires_at})")

        return chat_session

    async def add_user_message(self, session: ChatSession, message_text: str) -> None:
        """
        Add a user message to the chat session

        Args:
            session: Chat session to add message to
            message_text: Text of the user message
        """
        user_chat_message = ChatMessage(
            role="user",
            text=message_text,
            timestamp=datetime.now(timezone.utc)
        )
        session.messages.append(user_chat_message)
        session.updated_at = datetime.now(timezone.utc)

    async def add_model_message(
        self,
        session: ChatSession,
        message_text: str,
        function_calls: Optional[List[Dict[str, Any]]] = None,
        tool_results: Optional[List[Dict[str, Any]]] = None
    ) -> None:
        """
        Add a model message to the chat session

        Args:
            session: Chat session to add message to
            message_text: Text of the model message
            function_calls: Optional function calls made by the model
            tool_results: Optional tool execution results
        """
        model_chat_message = ChatMessage(
            role="model",
            text=message_text,
            timestamp=datetime.now(timezone.utc),
            function_calls=function_calls,
            tool_results=tool_results
        )
        session.messages.append(model_chat_message)
        session.updated_at = datetime.now(timezone.utc)

    async def create_gemini_chat(self, session: ChatSession, mcp_client: Any) -> Any:
        """
        Create or get a Gemini chat for the session

        Args:
            session: Chat session
            mcp_client: MCP client for tool integration

        Returns:
            Gemini chat object
        """
        if session.gemini_chat:
            logger.info(f"Reusing existing Gemini chat for session {session.user_id}:{session.chat_id}")
            return session.gemini_chat

        # Create new Gemini chat with history
        gemini_history = self._convert_to_gemini_history(session.messages)
        logger.debug(f"Creating new Gemini chat with history: {gemini_history}")
        gemini_chat = await self.gemini_client.create_chat(gemini_history, mcp_client)

        # Store the Gemini chat object in the session for reuse
        session.gemini_chat = gemini_chat
        logger.info(f"Created and stored new Gemini chat for session {session.user_id}:{session.chat_id}")

        return gemini_chat

    def _convert_to_gemini_history(self, messages: List[ChatMessage]) -> List[Dict[str, Any]]:
        """Convert chat messages to Gemini history format"""
        history = []
        for message in messages:
            history.append({
                "role": message.role,
                "text": message.text
            })
        return history



    async def get_chat_history(self, user_id: int, chat_id: int) -> Optional[ChatSession]:
        """
        Get chat history for a user and chat

        Args:
            user_id: User ID
            chat_id: Chat ID

        Returns:
            Chat session with history, or None if not found
        """
        session_key = self._get_session_key(user_id, chat_id)
        return self._chat_sessions.get(session_key)

    async def clear_chat_history(self, user_id: int, chat_id: int) -> bool:
        """
        Clear chat history for a user and chat

        Args:
            user_id: User ID
            chat_id: Chat ID

        Returns:
            True if history was cleared, False if no history existed
        """
        session_key = self._get_session_key(user_id, chat_id)
        if session_key in self._chat_sessions:
            del self._chat_sessions[session_key]
            logger.info(f"Cleared chat history for user {user_id}, chat {chat_id}")
            return True
        return False

    def get_session_stats(self) -> Dict[str, Any]:
        """
        Get statistics about current chat sessions

        Returns:
            Dictionary with session statistics
        """
        current_time = datetime.now(timezone.utc)
        total_sessions = len(self._chat_sessions)
        expired_sessions = 0
        active_sessions = 0

        for chat_session in self._chat_sessions.values():
            if current_time > chat_session.expires_at:
                expired_sessions += 1
            else:
                active_sessions += 1

        return {
            "total_sessions": total_sessions,
            "active_sessions": active_sessions,
            "expired_sessions": expired_sessions,
            "current_time": current_time.isoformat()
        }

    def _cleanup_expired_sessions(self) -> None:
        """
        Remove expired chat sessions from memory
        """
        current_time = datetime.now(timezone.utc)
        expired_keys = []

        for session_key, chat_session in self._chat_sessions.items():
            if current_time > chat_session.expires_at:
                expired_keys.append(session_key)

        for key in expired_keys:
            del self._chat_sessions[key]
            logger.debug(f"Cleaned up expired session: {key}")

        if expired_keys:
            logger.info(f"Cleaned up {len(expired_keys)} expired chat sessions")

    def force_cleanup_expired_sessions(self) -> int:
        """
        Force cleanup of expired sessions (useful for testing)

        Returns:
            Number of sessions cleaned up
        """
        initial_count = len(self._chat_sessions)
        self._cleanup_expired_sessions()
        return initial_count - len(self._chat_sessions)

    async def cleanup(self) -> None:
        """
        Cleanup chat service resources
        """
        try:
            # Clean up expired sessions first
            self._cleanup_expired_sessions()

            # Clear all remaining chat sessions
            self._chat_sessions.clear()

            self._initialized = False
            logger.info("Chat service cleanup completed")
        except Exception as e:
            logger.error(f"Error during chat service cleanup: {e}")
            raise
