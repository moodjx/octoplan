"""ConversationMachine: standalone orchestrator for LLM, Chat, and Tool services.

This replaces the previous inheritance-based bridge. It composes the existing
services and provides the conversation flow API expected by spires.
"""
from __future__ import annotations

from typing import Optional

from app.utils.logger import get_logger
from app.utils.error_handler import ExternalAPIError
from app.core.message.message_model import TlgMessage
from app.core.user.user_profile_model import UserProfile
from app.services.llm_service import LLMService
from app.services.chat_service import ChatService
from app.services.tool_service import ToolService

logger = get_logger(__name__)


class ConversationMachine:
    """Coordinates LLM, Chat, and Tool services for a conversation turn."""

    def __init__(self, llm_service: LLMService, chat_service: ChatService, tool_service: ToolService) -> None:
        self.llm_service = llm_service
        self.chat_service = chat_service
        self.tool_service = tool_service
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize all underlying services (idempotent)."""
        if self._initialized:
            return
        try:
            await self.llm_service.initialize()
            await self.chat_service.initialize()
            await self.tool_service.initialize()
            self._initialized = True
            logger.info("ConversationMachine initialized")
        except Exception as e:
            logger.error(f"Failed to initialize ConversationMachine: {e}", exc_info=True)
            raise

    async def process_user_message(self, user_message: TlgMessage, user_profile: UserProfile) -> Optional[str]:
        """Process a user message end-to-end and return the response text, or None."""
        if not self._initialized:
            logger.warning("ConversationMachine not initialized; initializing lazily")
            await self.initialize()

        if not user_message.text:
            logger.debug("Empty message text; skipping")
            return None

        try:
            # 1) Ensure chat session exists
            chat_session = await self.chat_service.get_or_create_session(user_profile.user_id, user_message.chat_id)

            # 2) Record user message
            await self.chat_service.add_user_message(chat_session, user_message.text)

            # 3) Get MCP client for tools
            mcp_client = await self.tool_service.get_mcp_client()

            # 4) Create Gemini chat bound to session and tools
            gemini_chat = await self.chat_service.create_gemini_chat(chat_session, mcp_client)

            # 5) Build context-aware prompt using latest profile and message
            prompt = self.llm_service.build_context_aware_prompt(user_message, user_profile)
            logger.info(f"Prompt for LLM: {prompt}")

            # 6) Let LLM service drive tool-calling loop and produce final text
            final_response = await self.llm_service.process_conversation_turn(gemini_chat, prompt, user_profile, self.tool_service)

            # 7) Record model response
            await self.chat_service.add_model_message(chat_session, final_response)

            logger.info(
                f"Conversation turn complete for user {user_profile.user_id} (msg {user_message.message_id})"
            )
            return final_response
        except ExternalAPIError:
            # Pass through known external API errors
            raise
        except Exception as e:
            # Normalize and propagate
            raise ExternalAPIError(message=f"Conversation processing error: {e}", original_error=e)

    async def get_chat_history(self, user_id: int, chat_id: int):
        if not self._initialized:
            await self.initialize()
        return await self.chat_service.get_chat_history(user_id, chat_id)

    async def clear_chat_history(self, user_id: int, chat_id: int) -> bool:
        if not self._initialized:
            await self.initialize()
        return await self.chat_service.clear_chat_history(user_id, chat_id)

    async def health_check(self) -> bool:
        try:
            if not self._initialized:
                await self.initialize()
            return await self.llm_service.health_check()
        except Exception as e:
            logger.error(f"ConversationMachine health check failed: {e}")
            return False

    async def cleanup(self) -> None:
        try:
            await self.chat_service.cleanup()
            await self.tool_service.cleanup()
            self._initialized = False
            logger.info("ConversationMachine cleanup complete")
        except Exception as e:
            logger.error(f"ConversationMachine cleanup error: {e}")
            raise
