"""
Spire Modules - Connections

Connection manager modules used by Spires.
These handle database, cache, and other external resource connections.
"""

from .mongodb.connection import DatabaseManager
from .mongodb.base_repository import BaseRepository
from .memcached.connection import MemcachedManager

__all__ = [
    "DatabaseManager",
    "BaseRepository",
    "MemcachedManager",
]
