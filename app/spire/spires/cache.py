"""
CacheSpire: Owns Memcached connection lifecycle and provides caching services.

Following Vert.x 5-inspired single responsibility principle:
- CacheSpire owns Memcached (cache layer)
- DBSpire owns MongoDB (database layer)
- Clean separation of concerns
"""
from __future__ import annotations

from app.spire.base import Spire
from app.spire_modules.connections.memcached.connection import MemcachedManager
from app.spire_modules.cache import CacheService
from app.utils.logger import get_logger

logger = get_logger(__name__)


class CacheSpire(Spire):
    """
    CacheSpire manages the Memcached connection lifecycle and provides caching services.
    
    Responsibilities:
    - Initialize and manage Memcached connection
    - Register cache_service for use by other Spires
    - Handle cache-related events via EventBus
    - Clean shutdown of cache connections
    
    Event Topics:
    - cache.get: Request to get a cached value
    - cache.set: Request to set a cached value
    - cache.delete: Request to delete a cached value
    - cache.invalidate: Request to invalidate cache entries
    """

    def __init__(self) -> None:
        super().__init__()
        self._memcached_manager: MemcachedManager | None = None

    async def on_start(self) -> None:
        """Initialize Memcached connection and register cache service."""
        logger.info("CacheSpire starting...")
        
        cfg = self.config
        
        # 1) Initialize Memcached connection
        self._memcached_manager = MemcachedManager(cfg.memcached)
        await self._memcached_manager.connect()
        logger.info("CacheSpire connected to Memcached")
        
        # 2) Create and register cache service
        cache_service = CacheService(self._memcached_manager)
        self.runtime.register_service("memcached_manager", self._memcached_manager)
        self.runtime.register_service("cache_service", cache_service)
        logger.info("CacheSpire registered cache_service")
        
        # 3) Subscribe to cache-related events (optional - for event-driven caching)
        # await self.event_bus.subscribe("cache.get", self._handle_cache_get)
        # await self.event_bus.subscribe("cache.set", self._handle_cache_set)
        # await self.event_bus.subscribe("cache.delete", self._handle_cache_delete)
        
        logger.info("CacheSpire started successfully")

    async def on_stop(self) -> None:
        """Clean shutdown of Memcached connection."""
        logger.info("CacheSpire stopping...")
        
        if self._memcached_manager:
            await self._memcached_manager.disconnect()
            logger.info("CacheSpire disconnected from Memcached")
        
        logger.info("CacheSpire stopped")

    # Optional: Event handlers for cache operations
    # These can be used for event-driven caching patterns
    
    # async def _handle_cache_get(self, event: Any) -> None:
    #     """Handle cache.get events"""
    #     key = event.get("key")
    #     if not key:
    #         return
    #     
    #     cache_service = self.runtime.service("cache_service")
    #     value = await cache_service.get(key)
    #     
    #     # Publish response
    #     await self.event_bus.publish("cache.get.response", {
    #         "key": key,
    #         "value": value,
    #         "request_id": event.get("request_id")
    #     })
    
    # async def _handle_cache_set(self, event: Any) -> None:
    #     """Handle cache.set events"""
    #     key = event.get("key")
    #     value = event.get("value")
    #     ttl = event.get("ttl")
    #     
    #     if not key or value is None:
    #         return
    #     
    #     cache_service = self.runtime.service("cache_service")
    #     success = await cache_service.set(key, value, ex=ttl)
    #     
    #     # Publish response
    #     await self.event_bus.publish("cache.set.response", {
    #         "key": key,
    #         "success": success,
    #         "request_id": event.get("request_id")
    #     })
    
    # async def _handle_cache_delete(self, event: Any) -> None:
    #     """Handle cache.delete events"""
    #     key = event.get("key")
    #     if not key:
    #         return
    #     
    #     cache_service = self.runtime.service("cache_service")
    #     success = await cache_service.delete(key)
    #     
    #     # Publish response
    #     await self.event_bus.publish("cache.delete.response", {
    #         "key": key,
    #         "success": success,
    #         "request_id": event.get("request_id")
    #     })

