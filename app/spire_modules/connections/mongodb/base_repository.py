"""
Base repository class for MongoDB operations with robustness features
"""

from app.utils.logger import get_logger
from typing import TypeVar, Generic, Optional, List, Dict, Any
from abc import ABC
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.errors import DuplicateKeyError
from pydantic import BaseModel

from .connection import DatabaseManager
from app.utils.retry import db_retry

logger = get_logger(__name__)

T = TypeVar('T', bound=BaseModel)


class BaseRepository(Generic[T], ABC):
    """
    Base repository class for MongoDB operations
    """

    def __init__(self, collection_name: str, model_class: type[T], database_manager: DatabaseManager):
        self.collection_name = collection_name
        self.model_class = model_class
        self.database_manager = database_manager
        self._collection: Optional[AsyncCollection] = None

    @property
    def collection(self) -> AsyncCollection:
        """
        Get the MongoDB collection
        """
        if self._collection is None:
            self._collection = self.database_manager.get_collection(self.collection_name)
        return self._collection
    
    @db_retry
    async def create(self, model: T) -> T:
        """
        Create a new document with retry logic for network failures
        """
        try:
            document = model.model_dump()
            result = await self.collection.insert_one(document)
            logger.debug(f"Created document in {self.collection_name} with id: {result.inserted_id}")
            return model
        except DuplicateKeyError as e:
            logger.warning(f"Duplicate key error in {self.collection_name}: {e}")
            raise
        except Exception as e:
            logger.error(f"Error creating document in {self.collection_name}: {e}", exc_info=True)
            raise
    
    async def find_by_id(self, doc_id: Any) -> Optional[T]:
        """
        Find a document by its ID
        """
        try:
            document = await self.collection.find_one({"_id": doc_id})
            if document:
                # Remove MongoDB's _id field before creating model
                document.pop("_id", None)
                return self.model_class(**document)
            return None
        except Exception as e:
            logger.error(f"Error finding document by id in {self.collection_name}: {e}", exc_info=True)
            raise
    
    async def find_one(self, filter_dict: Dict[str, Any]) -> Optional[T]:
        """
        Find a single document by filter (pymongo handles retries automatically)
        """
        try:
            document = await self.collection.find_one(filter_dict)
            if document:
                # Remove MongoDB's _id field before creating model
                document.pop("_id", None)
                return self.model_class(**document)
            return None
        except Exception as e:
            logger.error(f"Error finding document in {self.collection_name}: {e}", exc_info=True)
            raise

    @db_retry
    async def update_one(self, filter_dict: Dict[str, Any], update_dict: Dict[str, Any]) -> bool:
        """
        Update a single document with retry logic for network failures
        """
        try:
            result = await self.collection.update_one(filter_dict, {"$set": update_dict})
            logger.debug(f"Updated {result.modified_count} document(s) in {self.collection_name}")
            return result.modified_count > 0
        except Exception as e:
            logger.error(f"Error updating document in {self.collection_name}: {e}", exc_info=True)
            raise

    async def find_many_optimized(
        self,
        filter_dict: Dict[str, Any],
        limit: Optional[int] = None,
        sort_field: Optional[str] = None,
        sort_direction: int = -1,
        projection: Optional[Dict[str, int]] = None
    ) -> List[T]:
        """
        Optimized find_many with sorting and projection support

        Args:
            filter_dict: MongoDB filter
            limit: Maximum number of documents to return
            sort_field: Field to sort by
            sort_direction: 1 for ascending, -1 for descending
            projection: Fields to include/exclude

        Returns:
            List of model instances
        """
        try:
            cursor = self.collection.find(filter_dict, projection or {"_id": 0})

            if sort_field:
                cursor = cursor.sort(sort_field, sort_direction)

            if limit:
                cursor = cursor.limit(limit)

            documents = [doc async for doc in cursor]
            results = []
            for document in documents:
                # Remove MongoDB's _id field if not already excluded
                if "_id" in document:
                    document.pop("_id", None)
                results.append(self.model_class(**document))

            return results
        except Exception as e:
            logger.error(f"Error in optimized find_many for {self.collection_name}: {e}", exc_info=True)
            raise

    async def delete_one(self, filter_dict: Dict[str, Any]) -> bool:
        """
        Delete a single document
        """
        try:
            result = await self.collection.delete_one(filter_dict)
            logger.debug(f"Deleted {result.deleted_count} document(s) from {self.collection_name}")
            return result.deleted_count > 0
        except Exception as e:
            logger.error(f"Error deleting document from {self.collection_name}: {e}", exc_info=True)
            raise
    
    async def count(self, filter_dict: Optional[Dict[str, Any]] = None) -> int:
        """
        Count documents matching the filter
        """
        try:
            if filter_dict is None:
                filter_dict = {}
            count = await self.collection.count_documents(filter_dict)
            return count
        except Exception as e:
            logger.error(f"Error counting documents in {self.collection_name}: {e}", exc_info=True)
            raise
