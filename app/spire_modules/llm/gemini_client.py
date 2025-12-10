"""
Gemini API client for direct API connections without business logic
"""

import logging
import asyncio
from typing import Optional, Any, List, Dict
import google.genai as genai
from google.genai import types

from app.utils.config import LLMConfig
from app.core.llm.prompt_templates import SYSTEM_PROMPT, BEHAVIORAL_INSTRUCTIONS

from app.utils.retry import light_external_api_retry

logger = logging.getLogger(__name__)



class GeminiAPIError(Exception):
    """Exception raised for Gemini API errors"""
    pass


class GeminiClient:
    """
    Client for Gemini API connections - handles only API communication
    No business logic should be placed here
    """

    def __init__(self, config: LLMConfig):
        """
        Initialize Gemini client with configuration

        Args:
            config: LLM configuration containing API key and settings
        """
        self.config = config
        self._client = genai.Client(api_key=self.config.api_key)
        self._model = self.config.model

    async def initialize(self) -> None:
        """
        Initialize the Gemini client and model
        """
        try:
            # Configure the client with API key
            self._client = genai.Client(api_key=self.config.api_key)

            # Initialize the model
            self._model = self.config.model

            logger.info(f"Initialized Gemini client with model: {self.config.model}")

        except Exception as e:
            logger.error(f"Failed to initialize Gemini client: {e}")
            raise GeminiAPIError(f"Failed to initialize Gemini client: {e}")




    @light_external_api_retry
    async def generate_response(self, prompt: str) -> str:
        """
        Generate a response from Gemini API

        Args:
            prompt: The input prompt to send to Gemini

        Returns:
            Generated response text

        Raises:
            GeminiAPIError: If API call fails
        """
        if not self._model:
            raise GeminiAPIError("Gemini client not initialized. Call initialize() first.")

        try:
            logger.debug(f"Sending prompt to Gemini (length: {len(prompt)})")

            # Simple response generation without MCP tools
            # MCP tool integration is handled at the chat service level
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=self._model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=self.config.temperature,
                        max_output_tokens=self.config.max_tokens,
                        system_instruction=[SYSTEM_PROMPT, BEHAVIORAL_INSTRUCTIONS]
                    ),
                ),
                timeout=self.config.timeout
            )


            # Extract text from response
            if response.text:
                logger.debug(f"Received response from Gemini (length: {len(response.text)})")
                return response.text.strip()
            else:
                logger.warning("Gemini returned empty response")
                return "I'm sorry, I couldn't generate a response at the moment."

        except Exception as e:
            logger.error(f"Gemini API call failed: {e}")
            raise GeminiAPIError(f"Gemini API call failed: {e}")

    async def create_chat(
        self,
        history: Optional[List[Dict[str, Any]]] = None,
        mcp_client: Optional[Any] = None
    ) -> Any:
        """
        Create a new chat session with optional history and MCP tools

        Args:
            history: Optional chat history in Gemini format
            mcp_client: Optional connected MCP client instance for tool integration
                       (reused across tool calls to avoid spawning multiple MCP servers)

        Returns:
            Chat session object

        Raises:
            GeminiAPIError: If chat creation fails
        """
        if not self._model:
            raise GeminiAPIError("Gemini client not initialized. Call initialize() first.")

        try:
            logger.debug("Creating new Gemini chat session")

            # Convert history to Gemini format if provided
            gemini_history = []
            if history:
                for message in history:
                    gemini_history.append(types.Content(
                        role=message.get("role", "user"),
                        parts=[types.Part(text=message.get("text", ""))]
                    ))

            # Create chat with or without MCP tools based on provided client
            if mcp_client:
                logger.debug("Creating chat with MCP tools (reusing existing MCP client)")
                chat = self._client.aio.chats.create(
                    model=self._model,
                    config=types.GenerateContentConfig(
                        temperature=self.config.temperature,
                        max_output_tokens=self.config.max_tokens,
                        tools=[mcp_client.session],
                        automatic_function_calling=types.AutomaticFunctionCallingConfig(
                            disable=True  # We want to handle tool calls manually
                        ),
                        system_instruction=[SYSTEM_PROMPT, BEHAVIORAL_INSTRUCTIONS]
                    ),
                    history=gemini_history
                )
            else:
                logger.debug("Creating chat without MCP tools")
                chat = self._client.aio.chats.create(
                    model=self._model,
                    config=types.GenerateContentConfig(
                        temperature=self.config.temperature,
                        max_output_tokens=self.config.max_tokens,
                        system_instruction=[SYSTEM_PROMPT, BEHAVIORAL_INSTRUCTIONS]
                    ),
                    history=gemini_history
                )

            logger.debug("Gemini chat session created successfully")
            return chat

        except asyncio.TimeoutError as e:
            logger.error("Timed out creating Gemini chat")
            raise GeminiAPIError("Timeout creating Gemini chat")
        except Exception as e:
            logger.error(f"Failed to create Gemini chat: {e}")
            raise GeminiAPIError(f"Failed to create Gemini chat: {e}")

    async def send_chat_message(self, chat: Any, message: str) -> Any:
        """
        Send a message to an existing chat session

        Args:
            chat: Chat session object
            message: Message to send

        Returns:
            Response object with text and potential function calls

        Raises:
            GeminiAPIError: If message sending fails
        """
        try:
            logger.debug(f"Sending message to chat (length: {len(message)})")
            response = await asyncio.wait_for(chat.send_message(message), timeout=self.config.timeout)

            logger.debug("Received response from chat")
            return response

        except Exception as e:
            logger.error(f"Failed to send chat message: {e}")
            raise GeminiAPIError(f"Failed to send chat message: {e}")



    async def health_check(self) -> bool:
        """
        Check if the Gemini API is accessible

        Returns:
            True if API is accessible, False otherwise
        """
        try:
            if not self._model:
                await self.initialize()

            # Send a simple test prompt
            test_response = await self.generate_response("Hello")
            return bool(test_response)

        except Exception as e:
            logger.error(f"Gemini health check failed: {e}")
            return False
