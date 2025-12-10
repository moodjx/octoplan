"""
Memcached connection layer for caching
"""

from .connection import MemcachedManager, create_memcached_manager

__all__ = [
    "MemcachedManager",
    "create_memcached_manager",
]

