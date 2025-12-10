"""
MongoDB connection manager with connection pooling
"""

import inspect
from typing import Optional
from pymongo.asynchronous.mongo_client import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.asynchronous.collection import AsyncCollection

from app.utils.config import MongoConfig
from app.utils.logger import get_logger, LogContext


logger = get_logger(__name__)


class DatabaseManager:
    """
    MongoDB connection manager with connection pooling
    """

    def __init__(self, config: MongoConfig):
        self.config = config
        self._client: Optional[AsyncMongoClient] = None
        self._database: Optional[AsyncDatabase] = None

    async def connect(self) -> None:
        """
        Initialize MongoDB connection with connection pooling and built-in retries
        """
        try:
            logger.info("Connecting to MongoDB...")

            self._client = AsyncMongoClient(
                self.config.uri,
                maxPoolSize=self.config.max_pool_size,
                minPoolSize=self.config.min_pool_size,
                maxIdleTimeMS=self.config.max_idle_time_ms,
                serverSelectionTimeoutMS=30000,  # 30 second timeout for initial connection
                connectTimeoutMS=20000,  # 20 second timeout for socket connection
                retryWrites=True,  # Enable automatic retry for write operations
                retryReads=True,   # Enable automatic retry for read operations
            )

            # Test the connection
            await self._client.admin.command('ping')

            self._database = self._client[self.config.database]

            logger.info(f"Successfully connected to MongoDB database: {self.config.database}")

        except Exception as e:
            logger.error(f"Failed to connect to MongoDB: {e}", exc_info=True)
            raise

    async def disconnect(self) -> None:
        """
        Close MongoDB connection
        """
        if self._client is not None:
            logger.info("Disconnecting from MongoDB...")
            close_result = self._client.close()
            if inspect.isawaitable(close_result):
                await close_result
            self._client = None
            self._database = None
            logger.info("Disconnected from MongoDB")

    @property
    def database(self) -> AsyncDatabase:
        """
        Get the database instance
        """
        if self._database is None:
            raise RuntimeError("Database not connected. Call connect() first.")
        return self._database

    @property
    def client(self) -> AsyncMongoClient:
        """
        Get the client instance
        """
        if self._client is None:
            raise RuntimeError("Database not connected. Call connect() first.")
        return self._client

    def get_collection(self, name: str) -> AsyncCollection:
        """
        Get a collection by name
        """
        return self.database[name]

    async def create_indexes(self) -> None:
        """
        Create necessary indexes for optimal performance
        """
        try:
            logger.info("Creating database indexes...")

            # Users collection indexes
            users_collection = self.get_collection("users")
            await users_collection.create_index("id", unique=True)

            # User preferences collection indexes
            preferences_collection = self.get_collection("user_preferences")
            await preferences_collection.create_index("user_id", unique=True)

            # Chats collection indexes
            chats_collection = self.get_collection("chats")
            await chats_collection.create_index("id", unique=True)

            # Messages collection indexes
            messages_collection = self.get_collection("messages")
            # Compound unique index for message identification
            await messages_collection.create_index([("chat_id", 1), ("message_id", 1)], unique=True)
            # Compound index for chat queries with date sorting (most common query pattern)
            await messages_collection.create_index([("chat_id", 1), ("date", -1)])
            # Compound index for user queries with date sorting
            await messages_collection.create_index([("from_user_id", 1), ("date", -1)])
            # Single field indexes for fallback queries
            await messages_collection.create_index("from_user_id")
            await messages_collection.create_index("date")

            logger.info("Database indexes created successfully")

        except Exception as e:
            logger.error(f"Failed to create indexes: {e}", exc_info=True)
            raise


def create_database_manager(config: MongoConfig) -> DatabaseManager:
    """
    Create a new database manager instance
    """
    return DatabaseManager(config)
