"""SpireRuntime: central orchestrator for Spire applications.

- Owns the EventBus (in-memory, starts on first spawn)
- Holds global config and service registry (string-keyed)
- Spawns/binds spires and coordinates lifecycle
- HTTP app owned by TelegramSpire (accessed via runtime.app)
- Runs Uvicorn server programmatically in the same event loop

Vert.x 5-inspired features:
- Dual service retrieval: service() for singletons, service_factory() for spawnable instances
- async spawn() automatically starts EventBus on first call and starts each Spire immediately
- Spires own their I/O resources directly (no DI for I/O)
- Dependency injection only for business logic services
- Single event loop for all I/O (HTTP, DB, cache, etc.)
"""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Dict, List, Optional, Type

from fastapi import FastAPI
import uvicorn

from app.utils.config import AppConfig
from app.spire.bus.memory import InMemoryEventBus
from app.spire.bus.base import EventBus
from app.utils.logger import get_logger

logger = get_logger(__name__)


class SpireRuntime:
    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._event_bus: EventBus = InMemoryEventBus()
        self._services: Dict[str, Any] = {}
        self._service_factories: Dict[str, Callable[[], Any]] = {}
        self._spires: List[Any] = []
        self._app: Optional[FastAPI] = None
        self._event_bus_started = False

    # --- Core properties ---
    @property
    def config(self) -> AppConfig:
        return self._config

    @property
    def event_bus(self) -> EventBus:
        return self._event_bus

    @property
    def app(self) -> Optional[FastAPI]:
        return self._app

    # --- Services registry (explicit, string-keyed) ---
    # Inspired by Vert.x 5's customization methods (withMetrics, withTracer)

    def register_service(self, name: str, service: Any) -> None:
        """Register a singleton service instance.

        Use this for shared resources that should be reused across the application
        (e.g., database connections, cache clients, OAuth services).
        """
        self._services[name] = service

    def service(self, name: str) -> Any:
        """Get a singleton service instance.

        Returns the same instance every time for shared resources.
        Raises KeyError if service not found.
        """
        return self._services[name]

    def register_service_factory(self, name: str, factory: Callable[[], Any]) -> None:
        """Register a factory function for creating service instances.

        Use this for services that should be instantiated per-use
        (e.g., per-request handlers, stateful processors).

        Args:
            name: Service identifier
            factory: Callable that returns a new instance each time
        """
        self._service_factories[name] = factory

    def service_factory(self, name: str) -> Callable[[], Any]:
        """Get a factory function for creating new service instances.

        Returns a callable that creates a new instance each time it's called.
        Raises KeyError if factory not found.

        Example:
            factory = runtime.service_factory("message_processor")
            processor1 = factory()
            processor2 = factory()  # Different instance
        """
        return self._service_factories[name]

    # --- HTTP app coordination ---
    def set_http_app(self, app: FastAPI) -> None:
        self._app = app

    # --- Spire lifecycle ---
    async def spawn(self, spire_class: Type[Any], *args: Any, **kwargs: Any) -> Any:
        """Create instance, bind runtime, track, start, and return it.

        Vert.x 5-inspired deployment model:
        - Creates the Spire instance
        - Binds runtime to the instance
        - Tracks the instance
        - Immediately calls on_start() to initialize resources
        - Returns the started instance

        This unified approach simplifies Spire deployment and ensures
        resources are initialized in dependency order.

        Example:
            runtime = SpireRuntime(config)
            cache_spire = await runtime.spawn(CacheSpire)
            db_spire = await runtime.spawn(DBSpire)  # Can use cache_service
        """
        # Start EventBus on first spawn (runtime becomes active)
        if not self._event_bus_started:
            await self._event_bus.start()
            self._event_bus_started = True

        instance = spire_class(*args, **kwargs)
        setattr(instance, "_runtime", self)
        self._spires.append(instance)

        # Immediately start the Spire
        on_start = getattr(instance, "on_start", None)
        if callable(on_start):
            await on_start()

        return instance

    async def _stop_spires(self) -> None:
        """Stop all Spires in reverse order."""
        for spire in reversed(self._spires):
            on_stop = getattr(spire, "on_stop", None)
            if callable(on_stop):
                await on_stop()

    # --- Runtime lifecycle ---
    async def serve(self) -> None:
        """
        Start the HTTP server and run until interrupted.

        This method:
        1. Waits for TelegramSpire to create the FastAPI app
        2. Starts Uvicorn server programmatically in the current event loop
        3. Runs until interrupted (Ctrl+C or signal)

        This ensures everything (MongoDB, Memcached, HTTP) runs in ONE event loop.
        """
        # Wait for app to be registered by TelegramSpire
        if self._app is None:
            raise RuntimeError("No FastAPI app registered! TelegramSpire should have created it.")

        # Get server config
        server_config = self._config.server

        # Create Uvicorn server config
        config = uvicorn.Config(
            app=self._app,
            host=server_config.host,
            port=server_config.port,
            log_level=server_config.log_level,
            access_log=True,
        )

        # Create and run server in current event loop
        server = uvicorn.Server(config)
        logger.info(f"Starting HTTP server on {server_config.host}:{server_config.port}")

        try:
            await server.serve()
        except asyncio.CancelledError:
            logger.info("Server shutdown requested")
        finally:
            await self.stop()

    async def stop(self) -> None:
        """Stop all Spires and the EventBus."""
        logger.info("Stopping runtime...")
        await self._stop_spires()
        if self._event_bus_started:
            await self._event_bus.stop()
            self._event_bus_started = False
        logger.info("Runtime stopped")

