"""
Cache module - Cache service and protocol definitions
"""

from .cache_service import CacheService
from .cache_protocol import CacheServiceProtocol

__all__ = [
    "CacheService",
    "CacheServiceProtocol",
]

