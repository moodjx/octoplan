"""
Tool service for handling MCP operations and tool execution
"""

import logging
from typing import Optional, Dict, Any, List, Protocol, Tuple
from fastmcp import Client

from app.core.user.user_profile_model import UserProfile
from app.core.exceptions.google_calendar_exceptions import (
    GoogleCalendarCredentialsNotFoundError,
    GoogleCalendarCredentialsInactiveError
)
from app.utils.datetime_validator import DateTimeValidator
from app.utils.datetime_normalizer import DateTimeArgNormalizer

logger = logging.getLogger(__name__)


class ToolServiceProtocol(Protocol):
    """Protocol for tool service implementations"""

    async def execute_function_call(
        self,
        function_call: Any,
        user_profile: UserProfile
    ) -> Dict[str, Any]:
        """Execute a function call and return the result"""
        ...

    async def initialize(self) -> None:
        """Initialize the tool service"""
        ...

    async def cleanup(self) -> None:
        """Cleanup tool service resources"""
        ...


class ToolService:
    """
    Service for handling MCP operations and tool execution
    """

    def __init__(self, oauth_client_id: str, oauth_client_secret: str):
        """
        Initialize tool service

        Args:
            oauth_client_id: OAuth client ID for Google Calendar integration
            oauth_client_secret: OAuth client secret for Google Calendar integration
        """
        self._mcp_client = None
        self._initialized = False
        self._oauth_client_id = oauth_client_id
        self._oauth_client_secret = oauth_client_secret

    async def initialize(self) -> None:
        """Initialize the tool service with MCP client"""
        try:
            # Initialize MCP client with keep_alive=True for reusability
            # Following FastMCP documentation for persistent connections
            mcp_config = {
                "mcpServers": {
                    "calendar": {
                        "command": "uv",
                        "args": ["run", "fastmcp", "run", "src/main.py"],
                        "cwd": "/Users/mooditch/projects/octoplan/mcp_servers/mcp_calendar"
                    }
                }
            }
            # Create reusable client with persistent connection
            self._mcp_client = Client(mcp_config)

            if not self._mcp_client:
                raise RuntimeError("Failed to create MCP client - application requires MCP to function")

            self._initialized = True
            logger.info("Tool service initialized successfully with FastMCP client")
        except Exception as e:
            logger.error(f"Failed to initialize tool service: {e}")
            raise

    async def get_mcp_client(self) -> Optional[Client]:
        """
        Get the MCP client for use in conversation cycles

        Returns:
            MCP client if initialized, None otherwise
        """
        if not self._initialized:
            await self.initialize()
        return self._mcp_client

    def _maybe_normalize_datetime_args(self, tool_name: str, args: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        """Validate and normalize datetime args if needed.

        Returns a tuple (final_args, changed).
        """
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

    async def execute_function_call(
        self,
        function_call: Any
    ) -> Dict[str, Any]:
        """
        Execute a function call using MCP client with pre-validation and best-effort normalization.

        Args:
            function_call: Function call object from Gemini

        Returns:
            Tool execution result
        """
        if not self._initialized:
            await self.initialize()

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

            # Use the reusable MCP client
            mcp_client = await self.get_mcp_client()
            if mcp_client is None:
                raise RuntimeError("MCP client is not initialized")
            async with mcp_client as client:
                # Execute the tool call (credentials are handled by the MCP server)
                result = await client.call_tool(
                    function_call.name,
                    function_call.args
                )

                # If the tool returned a structured failure about datetime format, try one best-effort retry
                try:
                    needs_retry = False
                    message = None
                    # FastMCP CallToolResult may expose these attributes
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
                            result_retry = await client.call_tool(
                                function_call.name,
                                function_call.args
                            )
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

    def format_tool_results_for_gemini(self, tool_results: List[Dict[str, Any]]) -> str:
        """
        Format tool results for sending back to Gemini

        Args:
            tool_results: List of tool execution results

        Returns:
            Formatted string for Gemini
        """
        if not tool_results:
            return "No tool results to process."

        formatted_results = []
        for result in tool_results:
            if "error" in result:
                formatted_results.append(f"Tool {result['name']} failed: {result['error']}")
            else:
                formatted_results.append(f"Tool {result['name']} result: {result['result']}")

        return "\n".join(formatted_results)

    async def cleanup(self) -> None:
        """
        Cleanup tool service resources
        """
        try:
            # Close MCP client if it exists
            if self._mcp_client:
                try:
                    await self._mcp_client.__aexit__(None, None, None)
                except Exception as e:
                    logger.warning(f"Error closing MCP client: {e}")

            self._initialized = False
            logger.info("Tool service cleanup completed")
        except Exception as e:
            logger.error(f"Error during tool service cleanup: {e}")
            raise
