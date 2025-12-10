"""Base class for Spire actors.

Spires are single-threaded logical units that receive events via the EventBus.
They are stateless by default and may access shared services through the runtime.

Note: Using this base class is optional; runtime.spawn() binds _runtime even if
classes don't inherit from Spire.
"""
from __future__ import annotations

from typing import Any, Optional


class Spire:
    """Optional base class for Spire actors."""

    # Bound by SpireRuntime.spawn(); do not set manually
    _runtime: Any

    @property
    def runtime(self) -> Any:
        return getattr(self, "_runtime", None)

    @property
    def event_bus(self) -> Any:
        return self.runtime.event_bus if self.runtime else None

    @property
    def config(self) -> Any:
        return self.runtime.config if self.runtime else None

    async def on_start(self) -> None:  # lifecycle hook
        """Called when the runtime starts; may register subscriptions."""

    async def on_stop(self) -> None:  # lifecycle hook
        """Called when the runtime stops; cleanup resources."""

    async def on_event(self, topic: str, message: Any) -> None:
        """Default event handler; override in subclasses as needed."""
        # No-op by default
        return None

