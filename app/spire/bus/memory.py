"""In-memory asyncio EventBus implementation - simple and highly concurrent."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any, Dict, List

from app.spire.events import Handler, Message
from app.spire.bus.base import EventBus
from app.utils.logger import get_logger

logger = get_logger(__name__)


class InMemoryEventBus(EventBus):
    """
    Simple, lock-free EventBus implementation.

    Design principles:
    - No locks: All handlers run concurrently
    - Fire-and-forget publish: Spawns tasks and returns immediately
    - Request-reply: Direct await on first handler
    - Thread-safe: Uses asyncio's thread-safe data structures

    Concurrency model:
    - Multiple messages to the same topic run concurrently
    - Multiple handlers for the same topic run concurrently
    - Handlers are responsible for their own concurrency control if needed
    """

    def __init__(self) -> None:
        self._subs: Dict[str, List[Handler]] = defaultdict(list)
        self._started: bool = False

    def subscribe(self, topic: str, handler: Handler) -> None:
        """Subscribe a handler to a topic. Thread-safe."""
        if handler not in self._subs[topic]:
            self._subs[topic].append(handler)

    def unsubscribe(self, topic: str, handler: Handler) -> None:
        """Unsubscribe a handler from a topic. Thread-safe."""
        if handler in self._subs.get(topic, []):
            self._subs[topic].remove(handler)

    async def publish(self, topic: str, message: Message) -> None:
        """
        Publish a message to all subscribers (fire-and-forget).

        All handlers run concurrently without locks. Returns immediately
        after spawning tasks - does not wait for handlers to complete.
        """
        if not self._started:
            await self.start()

        # Get snapshot of handlers to avoid modification during iteration
        handlers = list(self._subs.get(topic, []))

        # Spawn all handlers concurrently (fire-and-forget)
        for handler in handlers:
            asyncio.create_task(handler(topic, message))

    async def request(self, topic: str, message: Message) -> Any:
        """
        Send a request and wait for response from the first handler.

        Directly awaits the handler without locks for maximum concurrency.
        """
        handlers = self._subs.get(topic, [])
        if not handlers:
            raise RuntimeError(f"No handler for topic: {topic}")

        # Use the first handler as the responder
        return await handlers[0](topic, message)  # type: ignore[return-value]

    async def request_with_timeout(
        self,
        topic: str,
        message: Message,
        timeout: float,
        operation_name: str = "EventBus operation"
    ) -> Any:
        """
        Send a request to EventBus with timeout protection.

        This is a reusable utility for all Spires to make timeout-protected
        requests without duplicating timeout logic.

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
        try:
            return await asyncio.wait_for(
                self.request(topic, message),
                timeout=timeout
            )
        except asyncio.TimeoutError:
            error_msg = f"{operation_name} timed out after {timeout}s"
            logger.error(f"{error_msg} (topic: {topic})")
            raise RuntimeError(error_msg)
        except RuntimeError as e:
            # Re-raise RuntimeError from EventBus (e.g., no handler found)
            logger.error(f"{operation_name} failed: {e}")
            raise

    async def start(self) -> None:
        """Start the EventBus."""
        self._started = True

    async def stop(self) -> None:
        """Stop the EventBus and clear all subscriptions."""
        self._started = False
        self._subs.clear()

