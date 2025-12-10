"""
Thin wrapper to build and run the SpireRuntime with explicit service registration.

Vert.x 5-inspired architecture:
- Single responsibility: Each Spire owns exactly one external resource
- Dependency-ordered startup: CacheSpire → DBSpire → TelegramSpire → etc.
- Clean separation: Cache layer (Memcached) separate from DB layer (MongoDB)
- Single event loop: All I/O (HTTP, DB, cache) runs in one asyncio event loop
"""
from __future__ import annotations

from app.utils.logger import get_logger
from app.utils.config import AppConfig
from app.spire.runtime import SpireRuntime
from app.spire.spires.cache import CacheSpire
from app.spire.spires.telegram import TelegramSpire
from app.spire.spires.calendar_agent import CalendarAgentSpire
from app.spire.spires.calendar_api import CalendarAPISpire
from app.spire.spires.db import DBSpire
from app.spire.spires.llm import LLMSpire



logger = get_logger(__name__)


async def build_runtime(config: AppConfig) -> SpireRuntime:
    """Create SpireRuntime and spawn core spires in dependency-safe order.

    Startup order (Vert.x 5-inspired):
    1. CacheSpire: Provides cache_service (Memcached) - owns I/O
    2. DBSpire: Provides repositories and domain services (MongoDB) - owns I/O
    3. TelegramSpire: Sets HTTP app used by others to add routes - owns I/O
    4. CalendarAPISpire: Relies on DB (repos) and HTTP app for OAuth callback route - owns I/O
    5. LLMSpire: Provides conversation services used by CalendarAgent - owns I/O
    6. CalendarAgentSpire: Consumes messages and uses services registered by other spires

    Note:
    - spawn() automatically starts EventBus on first call and starts each Spire immediately
    - Each Spire owns its I/O resources directly (no DI for I/O)
    - TelegramSpire creates and registers the FastAPI app
    """
    runtime = SpireRuntime(config)
    # Cache first: provides cache_service used by DB repositories
    await runtime.spawn(CacheSpire)
    # DB next: provides repositories and domain services (uses cache_service)
    await runtime.spawn(DBSpire)
    # Telegram next: creates FastAPI app and sets it in runtime
    await runtime.spawn(TelegramSpire)
    # Calendar API spire relies on DB (repos) and HTTP app for OAuth callback route
    await runtime.spawn(CalendarAPISpire)
    # LLM spire provides conversation services used by CalendarAgent
    await runtime.spawn(LLMSpire)
    # CalendarAgent consumes messages and uses services registered by DB/LLM spires
    await runtime.spawn(CalendarAgentSpire)
    return runtime


async def run_application(config: AppConfig) -> None:
    """
    Main entry point for the application.

    This function:
    1. Builds the SpireRuntime
    2. Spawns all Spires in dependency order
    3. Starts the HTTP server (Uvicorn) programmatically
    4. Runs everything in a single event loop

    This ensures all I/O (MongoDB, Memcached, HTTP) happens in ONE event loop,
    preventing the AsyncMongoClient event loop mismatch error.

    Architecture:
    - HTTP is a feature, not the product
    - Runtime owns Uvicorn + FastAPI
    - TelegramSpire creates the FastAPI app
    - Everything runs in the same event loop
    """
    logger.info("Building SpireRuntime and spawning Spires...")
    runtime = await build_runtime(config)

    logger.info("All Spires started successfully")
    logger.info(f"Starting HTTP server on {config.server.host}:{config.server.port}")

    # Start the HTTP server and run until interrupted
    # This runs Uvicorn in the current event loop
    await runtime.serve()
