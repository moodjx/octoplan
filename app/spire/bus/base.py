"""EventBus interface for Spire."""
from __future__ import annotations

from typing import Protocol, Any

from app.spire.events import Handler, Message


class EventBus(Protocol):
    """Protocol for EventBus implementations."""

    def subscribe(self, topic: str, handler: Handler) -> None:
        """Subscribe an async handler to a topic."""
        ...

    def unsubscribe(self, topic: str, handler: Handler) -> None:
        """Unsubscribe a handler from a topic."""
        ...

    async def publish(self, topic: str, message: Message) -> None:
        """Publish a message to a topic (fire-and-forget)."""
        ...

    async def request(self, topic: str, message: Message) -> Any:
        """Send a request expecting a response from a single handler.

        Simplicity-first: returns the value awaited from the first subscribed handler.
        """
        ...

    async def request_with_timeout(
        self,
        topic: str,
        message: Message,
        timeout: float,
        operation_name: str = "EventBus operation"
    ) -> Any:
        """Send a request with timeout protection.

        Args:
            topic: Event topic to request
            message: Message payload
            timeout: Timeout in seconds
            operation_name: Human-readable operation name for error messages

        Returns:
            Response from the handler

        Raises:
            RuntimeError: If request times out or handler not found
        """
        ...

    async def start(self) -> None:
        """Start the EventBus (optional for in-memory)."""
        ...

    async def stop(self) -> None:
        """Stop the EventBus and cleanup resources."""
        ...

