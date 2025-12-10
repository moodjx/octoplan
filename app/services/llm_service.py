"""
LLM service for handling core LLM operations and interactions
"""

import logging
from typing import Optional, Protocol, Any, List, Dict
from datetime import datetime, timezone

from app.spire_modules.llm.gemini_client import GeminiClient, GeminiAPIError
from app.core.message.message_model import TlgMessage
from app.core.user.user_profile_model import UserProfile
from app.core.llm.prompt_service import PromptService
from app.services.tool_service import ToolService
from app.utils.error_handler import ExternalAPIError
from app.core.exceptions.google_calendar_exceptions import (
    GoogleCalendarCredentialsNotFoundError,
    GoogleCalendarCredentialsInactiveError
)

logger = logging.getLogger(__name__)


class LLMServiceProtocol(Protocol):
    """Protocol for LLM service implementations"""

    async def process_conversation_turn(
        self,
        gemini_chat: Any,
        message: str,
        user_profile: UserProfile,
        tool_service: ToolService
    ) -> str:
        """Process a single conversation turn with tool calling"""
        ...

    async def generate_simple_response(
        self,
        prompt: str
    ) -> Optional[str]:
        """Generate a simple response without tool calling"""
        ...

    async def health_check(self) -> bool:
        """Check if LLM service is healthy"""
        ...


class LLMService:
    """
    Service for handling core LLM operations and interactions
    """

    def __init__(self, gemini_client: GeminiClient):
        """
        Initialize LLM service

        Args:
            gemini_client: Gemini API client for making API calls
        """
        self.gemini_client = gemini_client
        self.prompt_service = PromptService()
        self._initialized = False

    async def initialize(self) -> None:
        """
        Initialize the LLM service
        """
        try:
            await self.gemini_client.initialize()
            self._initialized = True
            logger.info("LLM service initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize LLM service: {e}")
            raise



    async def generate_simple_response(
        self,
        prompt: str
    ) -> Optional[str]:
        """
        Generate a simple response without tool calling

        Args:
            prompt: The prompt to send to the LLM

        Returns:
            Generated response text, or None if processing failed
        """
        if not self._initialized:
            logger.warning("LLM service not initialized")
            await self.initialize()

        if not prompt:
            logger.debug("No prompt provided, skipping LLM processing")
            return None

        try:
            response = await self.gemini_client.generate_response(prompt)
            logger.info(f"Generated simple LLM response (length: {len(response) if response else 0})")
            return response

        except GeminiAPIError as e:
            # Convert Gemini API errors to standardized errors
            raise ExternalAPIError(
                message=f"Gemini API error: {e}",
                original_error=e
            )
        except Exception as e:
            # Convert other errors to standardized errors
            raise ExternalAPIError(
                message=f"LLM processing error: {e}",
                original_error=e
            )

    async def process_conversation_turn(
        self,
        gemini_chat: Any,
        message: str,
        user_profile: UserProfile,
        tool_service: ToolService
    ) -> str:
        """
        Process a single conversation turn with tool calling

        Args:
            gemini_chat: Gemini chat session
            message: Message to send
            user_profile: User profile with OAuth credentials (already validated and refreshed)
            tool_service: Tool service for executing function calls

        Returns:
            Final response text after tool calling cycles

        SECURITY NOTE:
        - user_profile is loaded via UserService.get_user_profile() which validates and refreshes tokens
        - OAuth tokens are guaranteed to be fresh when this method is called
        - Only access_token is sent to MCP server (no refresh_token)
        """
        if not self._initialized:
            await self.initialize()

        try:
            max_cycles = 10  # Prevent infinite loops
            cycle_count = 0
            current_message = message

            while cycle_count < max_cycles:
                cycle_count += 1
                logger.debug(f"Starting conversation cycle {cycle_count}")

                # Send message to Gemini
                response = await gemini_chat.send_message(current_message)

                # Check if response has function calls
                if hasattr(response, 'function_calls') and response.function_calls:
                    logger.info(f"Received {len(response.function_calls)} function calls in cycle {cycle_count}")

                    # Add google calendar credentials and timezone from user profile to function_call.args
                    # SECURITY: OAuth token is already validated and refreshed in UserService.get_user_profile()
                    # Only access_token is included (no refresh_token, no expiry) - see GoogleCalendarCredentials.to_mcp_oauth_str()
                    for function_call in response.function_calls:
                        function_call.args["token"] = user_profile.google_calendar_credentials.to_mcp_oauth_str()
                        function_call.args["timezone"] = user_profile.timezone
                    

                    # Execute all function calls
                    tool_results = []
                    for function_call in response.function_calls:
                        tool_result = await tool_service.execute_function_call(function_call)
                        tool_results.append(tool_result)

                    # Prepare next message with tool results
                    current_message = tool_service.format_tool_results_for_gemini(tool_results)

                else:
                    # No function calls, this is the final response
                    if response.text:
                        logger.debug(f"Conversation cycle completed after {cycle_count} cycles")
                        return response.text
                    else:
                        logger.warning(f"Empty response from Gemini in cycle {cycle_count}")
                        return "I apologize, but I couldn't generate a proper response. Please try again."

            # If we reach here, we hit the max cycles limit
            logger.warning(f"Conversation cycle reached maximum limit of {max_cycles}")
            return "I apologize, but the conversation became too complex. Please try rephrasing your request."

        except GeminiAPIError as e:
            raise ExternalAPIError(
                message=f"Gemini API error during conversation: {e}",
                original_error=e
            )
        except Exception as e:
            raise ExternalAPIError(
                message=f"Error during conversation turn: {e}",
                original_error=e
            )

    def build_context_aware_prompt(
        self,
        user_message: TlgMessage,
        user_profile: UserProfile
    ) -> str:
        """
        Build a context-aware prompt for the user message

        Args:
            user_message: The user's message
            user_profile: Complete user profile

        Returns:
            Context-aware prompt string
        """
        return self.prompt_service.build_context_aware_prompt(user_message, user_profile)





    async def health_check(self) -> bool:
        """
        Check if the LLM service is healthy and operational

        Returns:
            True if service is healthy, False otherwise
        """
        try:
            if not self._initialized:
                await self.initialize()

            # Check if Gemini client is healthy
            return await self.gemini_client.health_check()

        except Exception as e:
            # Log error but don't raise for health checks
            logger.error(f"LLM service health check failed: {e}")
            return False
