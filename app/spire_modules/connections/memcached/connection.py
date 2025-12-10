"""
Memcached connection manager with connection pooling
"""

from typing import Optional, Any, Union
import aiomcache

from app.utils.config import MemcachedConfig
from app.utils.logger import get_logger

logger = get_logger(__name__)


class MemcachedManager:
    """
    Memcached connection manager with connection pooling and error handling
    
    Uses aiomcache for async operations with connection pooling.
    """
    
    def __init__(self, config: MemcachedConfig):
        self.config = config
        self._client: Optional[aiomcache.Client] = None
    
    async def connect(self) -> None:
        """
        Initialize Memcached connection with connection pooling
        """
        try:
            logger.info(f"Connecting to Memcached at {self.config.host}:{self.config.port}...")

            # Create Memcached client with connection pooling
            self._client = aiomcache.Client(
                host=self.config.host,
                port=self.config.port,
                pool_size=self.config.pool_size,
                pool_minsize=self.config.pool_minsize,
            )

            # Test the connection by setting and getting a test key
            test_key = b"__health_check__"
            await self._client.set(test_key, b"ok", exptime=10)
            result = await self._client.get(test_key)
            if result != b"ok":
                raise RuntimeError("Memcached health check failed: test key mismatch")
            await self._client.delete(test_key)

            logger.info("Successfully connected to Memcached")

        except Exception as e:
            logger.error(f"Failed to connect to Memcached: {e}", exc_info=True)
            raise
    
    async def disconnect(self) -> None:
        """
        Close Memcached connection and connection pool
        """
        if self._client is not None:
            logger.info("Disconnecting from Memcached...")
            await self._client.close()
            self._client = None
            logger.info("Disconnected from Memcached")

    @property
    def client(self) -> aiomcache.Client:
        """
        Get the Memcached client instance
        """
        if self._client is None:
            raise RuntimeError("Memcached not connected. Call connect() first.")
        return self._client
    
    async def health_check(self) -> bool:
        """
        Check if Memcached connection is healthy
        """
        try:
            if self._client is None:
                return False
            
            # Try to set and get a test key
            test_key = b"__health_check__"
            await self._client.set(test_key, b"ok", exptime=10)
            result = await self._client.get(test_key)
            await self._client.delete(test_key)
            
            return result == b"ok"
        except Exception as e:
            logger.warning(f"Memcached health check failed: {e}")
            return False
    
    async def get(self, key: str) -> Optional[str]:
        """
        Get a value from Memcached
        
        Args:
            key: The key to retrieve
            
        Returns:
            The value as a string, or None if not found
        """
        try:
            # aiomcache expects bytes for keys
            key_bytes = key.encode('utf-8')
            result = await self.client.get(key_bytes)
            
            if result is None:
                return None
            
            # Decode bytes to string
            return result.decode('utf-8')
        except Exception as e:
            logger.error(f"Failed to get key '{key}' from Memcached: {e}")
            return None
    
    async def set(self, key: str, value: Union[str, int, float], ex: Optional[int] = None) -> bool:
        """
        Set a value in Memcached
        
        Args:
            key: The key to set
            value: The value to set
            ex: Expiration time in seconds (default: 0 = no expiration)
        
        Returns:
            True if successful, False otherwise
        """
        try:
            # aiomcache expects bytes for both keys and values
            key_bytes = key.encode('utf-8')
            value_bytes = str(value).encode('utf-8')
            exptime = ex if ex is not None else 0
            
            await self.client.set(key_bytes, value_bytes, exptime=exptime)
            return True
        except Exception as e:
            logger.error(f"Failed to set key '{key}' in Memcached: {e}")
            return False
    
    async def delete(self, key: str) -> bool:
        """
        Delete a key from Memcached
        
        Args:
            key: The key to delete
            
        Returns:
            True if successful, False otherwise
        """
        try:
            key_bytes = key.encode('utf-8')
            result = await self.client.delete(key_bytes)
            # aiomcache returns True if deleted, False if key didn't exist
            return result
        except Exception as e:
            logger.error(f"Failed to delete key '{key}' from Memcached: {e}")
            return False
    
    async def exists(self, key: str) -> bool:
        """
        Check if a key exists in Memcached
        
        Note: Memcached doesn't have a native 'exists' command,
        so we use get() and check if the result is not None.
        
        Args:
            key: The key to check
            
        Returns:
            True if the key exists, False otherwise
        """
        try:
            key_bytes = key.encode('utf-8')
            result = await self.client.get(key_bytes)
            return result is not None
        except Exception as e:
            logger.error(f"Failed to check existence of key '{key}' in Memcached: {e}")
            return False


def create_memcached_manager(config: MemcachedConfig) -> MemcachedManager:
    """
    Factory function to create a Memcached manager instance
    
    Args:
        config: Memcached configuration
        
    Returns:
        MemcachedManager instance
    """
    return MemcachedManager(config)

