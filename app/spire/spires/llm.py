"""LLMSpire: owns direct connections to LLM API (Gemini) and MCP tools.

Following Vert.x-inspired architecture:
- Owns GeminiClient (direct API connection)
- Owns MCP client (tool execution)
- Manages chat sessions directly
- Implements conversation logic at spire level
- No nested service layers

Exposes conversation processing for other spires (e.g., CalendarAgentSpire).
"""
from __future__ import annotations

from typing import Optional, Dict, Any, List

from app.spire.base import Spire
from app.utils.logger import get_logger
from app.spire_modules.llm.gemini_client import GeminiClient, GeminiAPIError
from app.core.llm import PromptService
from app.utils.error_handler import ExternalAPIError
from app.utils.datetime_validator import DateTimeValidator
from app.utils.datetime_normalizer import DateTimeArgNormalizer
from app.spire.event_messages import (
    LLMConversationProcessRequest,
    ConversationHistoryLoadRequest,
    ConversationHistoryLoadResponse,
    ConversationHistorySaveRequest,
)
from app.spire.events import (
    LLM_CONVERSATION_PROCESS,
    CONVERSATION_HISTORY_LOAD,
    CONVERSATION_HISTORY_SAVE,
)

logger = get_logger(__name__)


# ============================================================================
# LLMSpire: Owns all LLM resources and conversation logic
# ============================================================================

class LLMSpire(Spire):
    """Owns Gemini client, MCP config, and all conversation logic.

    Vert.x-inspired design:
    - Direct ownership of I/O resources (Gemini client, MCP config)
    - STATELESS: No in-memory session storage
    - Loads conversation context from MongoDB on-demand via EventBus
    - Conversation processing logic at spire level
    - No nested service layers

    Concurrency Model:
    - Gemini Client: Shared instance is safe for concurrent async requests
      (Google's genai.Client async API supports parallel requests)
    - MCP Client: Creates new client instance per request to avoid
      shared `async with` context manager bottleneck
    - Conversation Context: Loaded from DB per request, no shared state
    - Result: Multiple users can process messages concurrently without blocking

    Context Management:
    - Starts with minimal context (5 messages) from DB
    - LLM can request more context via [NEED_CONTEXT:N] marker
    - Retries with expanded context up to 3 times
    - All messages persisted to MongoDB via DBSpire
    """

    def __init__(self) -> None:
        # I/O resources owned by this spire
        self._gemini_client: GeminiClient | None = None
        # Store MCP config instead of client instance to avoid shared context manager bottleneck
        self._mcp_config: Dict[str, Any] | None = None

        # Prompt service for context-aware prompts
        self._prompt_service = PromptService()

        # OAuth credentials for MCP
        self._oauth_client_id: str = ""
        self._oauth_client_secret: str = ""

        # Context management settings
        self._initial_context_size = 5  # Start with last 5 messages
        self._max_context_requests = 3  # Max retries when LLM requests more context

    async def on_start(self) -> None:
        cfg = self.config
        assert cfg is not None, "Runtime config not available"

        # Initialize Gemini client (owned by this spire)
        self._gemini_client = GeminiClient(cfg.llm)
        await self._gemini_client.initialize()
        logger.info("LLMSpire: Gemini client initialized")

        # Store OAuth credentials for MCP
        self._oauth_client_id = cfg.mcp_calendar_service_account_oauth_client_id
        self._oauth_client_secret = cfg.mcp_calendar_service_account_oauth_client_secret

        # Initialize MCP config (store config, not client instance)
        self._initialize_mcp_config()
        logger.info("LLMSpire: MCP config initialized")

        # Subscribe to LLM conversation events
        self.event_bus.subscribe(LLM_CONVERSATION_PROCESS, self._on_conversation_process)
        logger.info("LLMSpire subscribed to LLM_CONVERSATION_PROCESS")

        logger.info("LLMSpire started")

    async def on_stop(self) -> None:
        # No cleanup needed - stateless design
        # MCP clients are created per-request and cleaned up after use
        # Conversation context is stored in MongoDB via DBSpire
        logger.info("LLMSpire stopped")

    # ========================================================================
    # MCP Client Management (previously ToolService)
    # ========================================================================

    def _initialize_mcp_config(self) -> None:
        """
        Initialize the MCP configuration.

        CONCURRENCY NOTE: We store the config instead of a client instance to avoid
        the shared `async with` context manager bottleneck. Each tool execution creates
        its own MCP client instance, allowing multiple users to execute tools concurrently.
        """
        try:
            self._mcp_config = {
                "mcpServers": {
                    "calendar": {
                        "command": "uv",
                        "args": ["run", "fastmcp", "run", "src/main.py"],
                        "cwd": "/Users/mooditch/projects/octoplan/mcp_servers/mcp_calendar"
                    }
                }
            }
            logger.info("MCP config initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize MCP config: {e}")
            raise

    # ========================================================================
    # Conversation Context Management (DB-backed, stateless)
    # ========================================================================

    async def _load_conversation_context(
        self,
        user_id: int,
        chat_id: int,
        limit: int = 5,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Load conversation history from MongoDB via DBSpire.

        Returns messages in Gemini format, ready to be used as chat history.
        Messages are returned in chronological order (oldest first).

        Args:
            user_id: User ID
            chat_id: Chat ID
            limit: Maximum number of messages to load (default: 5)
            offset: Number of messages to skip for pagination (default: 0)

        Returns:
            List of messages in Gemini format
        """
        try:
            request = ConversationHistoryLoadRequest(
                user_id=user_id,
                chat_id=chat_id,
                limit=limit,
                offset=offset
            )

            response = await self.event_bus.request(
                CONVERSATION_HISTORY_LOAD,
                request.model_dump()
            )

            if response and isinstance(response, dict):
                # Parse response
                load_response = ConversationHistoryLoadResponse(**response)
                logger.debug(
                    f"Loaded {len(load_response.messages)} messages for user {user_id}, "
                    f"chat {chat_id} (total: {load_response.total_count})"
                )
                return load_response.messages
            else:
                logger.warning(f"Failed to load conversation history for user {user_id}, chat {chat_id}")
                return []

        except Exception as e:
            logger.error(f"Error loading conversation context: {e}", exc_info=True)
            return []

    async def _save_conversation_message(
        self,
        user_id: int,
        chat_id: int,
        role: str,
        content: str,
        function_calls: Optional[List[Dict[str, Any]]] = None,
        tool_results: Optional[List[Dict[str, Any]]] = None
    ) -> bool:
        """
        Save a conversation message to MongoDB via DBSpire.

        Args:
            user_id: User ID
            chat_id: Chat ID
            role: Message role ('user' or 'assistant')
            content: Message text content
            function_calls: Optional function calls made by assistant
            tool_results: Optional tool execution results

        Returns:
            True if successful, False otherwise
        """
        try:
            request = ConversationHistorySaveRequest(
                user_id=user_id,
                chat_id=chat_id,
                role=role,
                content=content,
                function_calls=function_calls,
                tool_results=tool_results
            )

            success = await self.event_bus.request(
                CONVERSATION_HISTORY_SAVE,
                request.model_dump()
            )

            if success:
                logger.debug(f"Saved {role} message for user {user_id}, chat {chat_id}")
                return True
            else:
                logger.warning(f"Failed to save {role} message for user {user_id}, chat {chat_id}")
                return False

        except Exception as e:
            logger.error(f"Error saving conversation message: {e}", exc_info=True)
            return False

    async def _create_mcp_client(self) -> Any:
        """
        Create a new MCP client for this request.

        Each request gets its own MCP client to avoid shared context manager bottlenecks.
        The client should be properly cleaned up after use with __aexit__().
        """
        # Validate MCP config is initialized
        if self._mcp_config is None:
            raise RuntimeError("MCP config is not initialized")

        from fastmcp import Client
        # Create and connect the MCP client using context manager
        mcp_client = Client(self._mcp_config)
        await mcp_client.__aenter__()

        logger.debug("Created new MCP client for request")
        return mcp_client

    async def _create_gemini_chat(self, history: List[Dict[str, Any]], mcp_client: Any) -> Any:
        """
        Create a Gemini chat with the given history and MCP client.

        This is a stateless operation - creates a fresh chat object for each request.

        Args:
            history: Conversation history in Gemini format
            mcp_client: MCP client for tool execution

        Returns:
            Gemini chat object
        """
        logger.debug(f"Creating Gemini chat with {len(history)} messages in history")
        gemini_chat = await self._gemini_client.create_chat(history, mcp_client)
        return gemini_chat

    # ========================================================================
    # Tool Execution (previously ToolService)
    # ========================================================================

    def _maybe_normalize_datetime_args(self, tool_name: str, args: Dict[str, Any]) -> tuple[Dict[str, Any], bool]:
        """Validate and normalize datetime args if needed. Returns (final_args, changed)."""
        # First validate as-is
        is_valid, _ = DateTimeValidator.validate_tool_parameters(tool_name, args)
        if is_valid:
            return args, False

        # Try to normalize known keywords/date-only into ISO
        normalized_args, changed = DateTimeArgNormalizer.normalize_tool_args(tool_name, args)
        if not changed:
            return args, False

        # Re-validate; if still invalid, we'll still use normalized_args but mark changed
        is_valid_after, _ = DateTimeValidator.validate_tool_parameters(tool_name, normalized_args)
        if not is_valid_after:
            logger.debug("Datetime args remained invalid after normalization; proceeding with best-effort values")
        else:
            logger.info("Datetime args normalized to valid ISO format for tool call")
        return normalized_args, True

    async def _execute_function_call(self, function_call: Any, mcp_client: Any) -> Dict[str, Any]:
        """
        Execute a function call using the session's MCP client with pre-validation and best-effort normalization.

        CONCURRENCY NOTE: Reuses the MCP client from the session to avoid spawning multiple MCP servers.
        Each session has its own MCP client, allowing multiple users to execute tools concurrently.

        Args:
            function_call: The function call to execute
            mcp_client: The MCP client from the session (already connected)
        """
        try:
            logger.info(f"Executing function call: {function_call.name}")
            logger.debug(f"Function arguments: {function_call.args}")

            # Best-effort normalization for datetime parameters before calling the tool
            try:
                updated_args, changed = self._maybe_normalize_datetime_args(function_call.name, function_call.args)
                if changed:
                    function_call.args = updated_args
                    logger.debug(f"Normalized function arguments: {function_call.args}")
            except Exception as norm_err:
                logger.warning(f"Datetime normalization skipped due to error: {norm_err}")

            # Execute the tool call using the session's MCP client
            result = await mcp_client.call_tool(function_call.name, function_call.args)

            # If the tool returned a structured failure about datetime format, try one best-effort retry
            try:
                needs_retry = False
                message = None
                if hasattr(result, "is_error") and getattr(result, "is_error"):
                    needs_retry = True
                sc = getattr(result, "structured_content", None)
                if isinstance(sc, dict):
                    if sc.get("success") is False:
                        needs_retry = True
                        message = sc.get("message")
                data = getattr(result, "data", None)
                if hasattr(data, "success") and getattr(data, "success") is False:
                    needs_retry = True
                    if not message:
                        message = getattr(data, "message", None)

                if needs_retry:
                    # Attempt normalization and single retry only if it would change args
                    updated_args, changed = self._maybe_normalize_datetime_args(function_call.name, function_call.args)
                    if changed:
                        logger.info(f"Retrying tool call {function_call.name} with normalized datetime args due to prior failure: {message}")
                        function_call.args = updated_args
                        result_retry = await mcp_client.call_tool(function_call.name, function_call.args)
                        logger.info(f"Tool call {function_call.name} retry executed successfully")
                        return {
                            "name": function_call.name,
                            "result": result_retry
                        }
            except Exception as retry_err:
                logger.warning(f"Post-call retry skipped due to error: {retry_err}")

            logger.info(f"Tool call {function_call.name} executed successfully")
            logger.info(f"Tool call result: {result}")
            return {
                "name": function_call.name,
                "result": result
            }

        except Exception as e:
            error_msg = f"Error executing function call {function_call.name}: {e}"
            logger.error(error_msg)
            return {
                "name": function_call.name,
                "error": error_msg
            }

    def _format_tool_results_for_gemini(self, tool_results: List[Dict[str, Any]]) -> str:
        """Format tool results for sending back to Gemini"""
        if not tool_results:
            return "No tool results to process."

        formatted_results = []
        for result in tool_results:
            if "error" in result:
                formatted_results.append(f"Tool {result['name']} failed: {result['error']}")
            else:
                formatted_results.append(f"Tool {result['name']} result: {result['result']}")

        return "\n".join(formatted_results)

    # ========================================================================
    # Conversation Processing (previously LLMService + ConversationMachine)
    # ========================================================================

    async def _process_conversation_turn(
        self,
        gemini_chat: Any,
        message: str,
        request: LLMConversationProcessRequest,
        mcp_client: Any
    ) -> str:
        """Process a single conversation turn with tool calling.

        Args:
            gemini_chat: Gemini chat instance
            message: The prompt message to send
            request: LLMConversationProcessRequest containing user context and OAuth credentials
            mcp_client: The MCP client from the session (for tool execution)

        Returns:
            Final response text from the LLM
        """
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

                    # Add google calendar credentials and timezone from request to function_call.args
                    # SECURITY: OAuth token is already validated and refreshed in UserService.get_user_profile()
                    # Only access_token is included (no refresh_token) - see GoogleCalendarCredentials.to_mcp_oauth_str()
                    for function_call in response.function_calls:
                        # Only add OAuth token if user has Google Calendar connected
                        if request.has_google_calendar and request.google_calendar_oauth_token:
                            function_call.args["token"] = request.google_calendar_oauth_token
                        function_call.args["timezone"] = request.user_timezone

                    # Execute all function calls using the session's MCP client
                    tool_results = []
                    for function_call in response.function_calls:
                        tool_result = await self._execute_function_call(function_call, mcp_client)
                        tool_results.append(tool_result)

                    # Prepare next message with tool results
                    current_message = self._format_tool_results_for_gemini(tool_results)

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

    def _build_context_aware_prompt(
        self,
        request: LLMConversationProcessRequest
    ) -> str:
        """Build a context-aware prompt from the conversation request.

        Args:
            request: LLMConversationProcessRequest containing message and user context

        Returns:
            Context-aware prompt string for the LLM
        """
        return self._prompt_service.build_context_aware_prompt_from_request(request)

    # ========================================================================
    # EventBus Handlers
    # ========================================================================

    async def _on_conversation_process(self, topic: str, message: Any) -> Optional[str]:
        """
        Handle LLM_CONVERSATION_PROCESS event.

        Receives a validated LLMConversationProcessRequest containing all necessary fields
        for processing a conversation turn. This is a lightweight message that contains
        only the essential data extracted from TlgMessage and UserProfile models.

        Args:
            topic: Event topic (LLM_CONVERSATION_PROCESS)
            message: Dictionary containing LLMConversationProcessRequest fields

        Returns:
            The LLM response text or None if processing fails
        """
        logger.debug(f"Received LLM conversation processing request: {message}")

        # Validate and parse the request using Pydantic
        try:
            request = LLMConversationProcessRequest(**message)
        except Exception as e:
            logger.error(f"Failed to parse LLMConversationProcessRequest: {e}")
            return None

        return await self.process_user_message(request)

    # ========================================================================
    # Adaptive Context Loading
    # ========================================================================

    def _detect_context_request(self, response: str) -> Optional[int]:
        """
        Detect if LLM is requesting more context via [NEED_CONTEXT:N] marker.

        Args:
            response: LLM response text

        Returns:
            Number of additional messages requested, or None if no request detected
        """
        import re
        match = re.search(r'\[NEED_CONTEXT:(\d+)\]', response)
        if match:
            return int(match.group(1))
        return None

    def _strip_context_marker(self, response: str) -> str:
        """
        Remove [NEED_CONTEXT:N] marker from response.

        Args:
            response: LLM response text

        Returns:
            Response with marker removed
        """
        import re
        return re.sub(r'\[NEED_CONTEXT:\d+\]', '', response).strip()

    async def _process_with_adaptive_context(
        self,
        request: LLMConversationProcessRequest,
        prompt: str,
        mcp_client: Any
    ) -> str:
        """
        Process conversation with adaptive context loading.

        Starts with minimal context (5 messages) and loads more if LLM requests it
        via [NEED_CONTEXT:N] marker. Retries up to max_context_requests times.

        Args:
            request: Conversation process request
            prompt: Context-aware prompt for LLM
            mcp_client: MCP client for tool execution

        Returns:
            Final LLM response (with context markers stripped)
        """
        context_limit = self._initial_context_size
        retry_count = 0
        response = ""  # Initialize to avoid unbound variable warning

        while retry_count <= self._max_context_requests:
            # Load conversation context from DB
            conversation_history = await self._load_conversation_context(
                request.user_id,
                request.chat_id,
                limit=context_limit
            )
            logger.debug(
                f"Loaded {len(conversation_history)} messages from DB "
                f"(limit={context_limit}, retry={retry_count})"
            )

            # Create Gemini chat with current context
            gemini_chat = await self._create_gemini_chat(conversation_history, mcp_client)

            # Process conversation turn
            response = await self._process_conversation_turn(
                gemini_chat, prompt, request, mcp_client
            )

            # Check if LLM is requesting more context
            requested_messages = self._detect_context_request(response)

            if requested_messages is None:
                # No context request - we're done
                logger.debug(f"Conversation completed successfully (retry_count={retry_count})")
                return response

            # LLM is requesting more context
            retry_count += 1

            if retry_count > self._max_context_requests:
                # Max retries exceeded - return response without marker
                logger.warning(
                    f"Max context requests ({self._max_context_requests}) exceeded. "
                    f"Returning response without additional context."
                )
                return self._strip_context_marker(response)

            # Load more context and retry
            context_limit += requested_messages
            logger.info(
                f"LLM requested {requested_messages} more messages. "
                f"Retrying with limit={context_limit} (retry {retry_count}/{self._max_context_requests})"
            )

        # Should never reach here, but just in case
        logger.error("Unexpected exit from adaptive context loop")
        return response

    # ========================================================================
    # Public API (previously ConversationMachine)
    # ========================================================================

    async def process_user_message(self, request: LLMConversationProcessRequest) -> Optional[str]:
        """Process a user message end-to-end and return the response text, or None.

        This is the main entry point for conversation processing, called by CalendarAgentSpire.

        Stateless Design with Adaptive Context Loading:
        1. Load minimal conversation context (5 messages) from DB
        2. Save user message to DB immediately
        3. Create fresh Gemini chat with loaded context
        4. Process conversation turn
        5. If LLM requests more context via [NEED_CONTEXT:N] marker:
           - Load N more messages from DB
           - Retry conversation turn (max 3 retries)
        6. Save assistant response to DB
        7. Clean up MCP client

        Args:
            request: Validated LLMConversationProcessRequest containing all necessary fields

        Returns:
            The LLM response text or None if processing fails
        """
        if not request.text:
            logger.debug("Empty message text; skipping")
            return None

        mcp_client = None
        try:
            # 1) Save user message to DB immediately
            await self._save_conversation_message(
                request.user_id,
                request.chat_id,
                role="user",
                content=request.text
            )

            # 2) Create MCP client for this request
            mcp_client = await self._create_mcp_client()

            # 3) Build context-aware prompt using latest profile and message
            prompt = self._build_context_aware_prompt(request)
            logger.info(f"Prompt for LLM: {prompt}")

            # 4) Process conversation with adaptive context loading
            final_response = await self._process_with_adaptive_context(
                request, prompt, mcp_client
            )

            # 5) Save assistant response to DB
            await self._save_conversation_message(
                request.user_id,
                request.chat_id,
                role="assistant",
                content=final_response
            )

            logger.info(
                f"Conversation turn complete for user {request.user_id} (msg {request.message_id})"
            )
            return final_response

        except ExternalAPIError:
            # Pass through known external API errors
            raise
        except Exception as e:
            # Normalize and propagate
            raise ExternalAPIError(message=f"Conversation processing error: {e}", original_error=e)
        finally:
            # Clean up MCP client
            if mcp_client:
                try:
                    await mcp_client.__aexit__(None, None, None)
                    logger.debug("Cleaned up MCP client")
                except Exception as e:
                    logger.warning(f"Error cleaning up MCP client: {e}")

    async def get_chat_history(self, user_id: int, chat_id: int, limit: int = 20) -> List[Dict[str, Any]]:
        """
        Get conversation history for a user and chat from MongoDB.

        Args:
            user_id: User ID
            chat_id: Chat ID
            limit: Maximum number of messages to load (default: 20)

        Returns:
            List of messages in Gemini format
        """
        return await self._load_conversation_context(user_id, chat_id, limit=limit)

    async def clear_chat_history(self, user_id: int, chat_id: int) -> bool:
        """
        Clear conversation history for a user and chat.

        Note: This would require a new EventBus event to delete messages from MongoDB.
        For now, this is not implemented as we want to preserve conversation history.
        """
        logger.warning(f"clear_chat_history called but not implemented (preserving history for user {user_id}, chat {chat_id})")
        return False

    async def health_check(self) -> bool:
        """Check if the LLM service is healthy and operational"""
        try:
            if self._gemini_client:
                return await self._gemini_client.health_check()
            return False
        except Exception as e:
            logger.error(f"LLMSpire health check failed: {e}")
            return False

