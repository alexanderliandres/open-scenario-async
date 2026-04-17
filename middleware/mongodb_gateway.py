from typing import Dict, List, Optional, Any, Union
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from utils.features.status_codes import StatusCode
from utils.features.logger import setup_logger
from .basic_middleware import BasicMiddleware

logger = setup_logger(__name__)

class MongoDBGateway(BasicMiddleware):
    """Gateway for MongoDB operations, implemented as a scenario middleware."""

    def __init__(self, app=None, _id=None, description=None, title=None,
                 connection_string: str = "mongodb://localhost:27017",
                 database_name: str = "scenario", interfaces: Dict = None):
        """
        Initialize MongoDB Gateway.

        Args:
            app: Parent application instance
            _id: Middleware identifier
            description: Middleware description
            title: Middleware title (used as description if description not provided)
            connection_string: MongoDB connection string
            database_name: Name of the database to use
            interfaces: Dictionary of interface objects
        """
        try:
            # MongoDB configuration
            self.connection_string = connection_string
            self.database_name = database_name
            self._client: Optional[AsyncIOMotorClient] = None
            self._db: Optional[AsyncIOMotorDatabase] = None

            # Initialize parent class
            super().__init__(
                app=app,
                _id=_id,
                description=description or title or "MongoDB Gateway",
                interfaces=interfaces,
            )

        except Exception as e:
            logger.error(f"Failed to initialize MongoDBGateway: {str(e)}")

    def get_parse_data(self) -> Dict[str, Any]:
        """Get data attributes for Parse."""
        result = {
            "id": getattr(self, 'id', None),
            "title": getattr(self, 'title', self.description),
            "description": getattr(self, 'description', 'MongoDB Gateway'),
            "type": getattr(self, 'type', 'middleware'),
            "sub_type": getattr(self, 'sub_type', 'mongodb_gateway')
        }

        # Add MongoDB specific data
        result.update({
            "connection_string": self.connection_string,
            "database_name": self.database_name,
            "connected": self._client is not None,
            "client_info": str(self._client) if self._client else None,
            "interface_count": len(self._interfaces)
        })

        return result

    async def _init(self) -> int:
        """Initialize MongoDB Gateway."""
        try:
            # Call parent init first
            init_result = await super()._init()
            if init_result != StatusCode.SUCCESS:
                return init_result

            # Add state indicators
            await self.add_state_indicator(_id="connected", title="Connected", value=False)
            await self.add_state_indicator(_id="database", title="Database", value=self.database_name)
            await self.add_state_indicator(_id="collections", title="Collections", value=0)

            # Add actions
            await self.add_action(method=self.connect, title="Connect", description="Connect to MongoDB")
            await self.add_action(method=self.disconnect, title="Disconnect", description="Disconnect from MongoDB")

            return StatusCode.SUCCESS

        except Exception as e:
            logger.error(f"Failed to initialize MongoDB Gateway: {str(e)}")
            return StatusCode.FAILURE

    async def connect(self) -> int:
        """Establish connection to MongoDB."""
        try:
            self._client = AsyncIOMotorClient(self.connection_string)
            self._db = self._client[self.database_name]
            # Verify connection
            await self._db.command('ping')

            # Update state indicators
            await self.update_state_indicator("connected", True)

            # Get collection count
            collections = await self._db.list_collection_names()
            await self.update_state_indicator("collections", len(collections))

            logger.info("Connected to MongoDB")
            await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to connect to MongoDB: {str(e)}")
            await self.update_state_indicator("connected", False)
            await self.update()
            return StatusCode.FAILURE

    async def disconnect(self) -> int:
        """Close MongoDB connection."""
        try:
            if self._client is not None:
                self._client.close()
                self._client = None
                self._db = None

                # Update state indicators
                await self.update_state_indicator("connected", False)
                await self.update_state_indicator("collections", 0)

                logger.info("Disconnected from MongoDB")
                await self.update()
            return StatusCode.SUCCESS
        except Exception as e:
            logger.error(f"Failed to disconnect: {str(e)}")
            return StatusCode.FAILURE

    def is_connected(self) -> bool:
        """Check if connected to MongoDB."""
        return self._client is not None and self._db is not None

    def get_database(self) -> Optional[AsyncIOMotorDatabase]:
        """Get the database instance for interfaces to use."""
        return self._db

    async def update(self) -> int:
        """Update MongoDB Gateway state."""
        try:
            # Update collections count if connected
            if self.is_connected():
                try:
                    collections = await self._db.list_collection_names()
                    await self.update_state_indicator("collections", len(collections))
                except Exception as e:
                    logger.warning(f"Failed to update collections count: {str(e)}")

            return await super().update()
        except Exception as e:
            logger.error(f"Failed to update MongoDB Gateway: {str(e)}")
            return StatusCode.FAILURE

    async def create_collection(self, collection_name: str,
                              options: Optional[Dict[str, Any]] = None) -> bool:
        """
        Create a new collection.

        Args:
            collection_name: Name of the collection to create
            options: Optional collection creation options

        Returns:
            bool: True if collection was created successfully
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return False

            # Check if collection exists
            collections = await self._db.list_collection_names()
            if collection_name in collections:
                logger.info(f"Collection {collection_name} already exists")
                return True

            # Create collection
            await self._db.create_collection(collection_name, **(options or {}))
            logger.info(f"Created collection {collection_name}")

            # Update collections count
            await self.update()
            return True

        except Exception as e:
            logger.error(f"Error creating collection: {str(e)}")
            return False

    async def insert_one(self, collection_name: str, document: Dict[str, Any]) -> Optional[str]:
        """
        Insert a single document.

        Args:
            collection_name: Name of the collection
            document: Document to insert

        Returns:
            str: Inserted document ID if successful
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return None

            result = await self._db[collection_name].insert_one(document)
            return str(result.inserted_id)

        except Exception as e:
            logger.error(f"Error inserting document: {str(e)}")
            return None

    async def insert_many(self, collection_name: str,
                         documents: List[Dict[str, Any]]) -> List[str]:
        """
        Insert multiple documents.

        Args:
            collection_name: Name of the collection
            documents: List of documents to insert

        Returns:
            List[str]: List of inserted document IDs
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return []

            result = await self._db[collection_name].insert_many(documents)
            return [str(id) for id in result.inserted_ids]

        except Exception as e:
            logger.error(f"Error inserting documents: {str(e)}")
            return []

    async def find_one(self, collection_name: str,
                      query: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Find a single document.

        Args:
            collection_name: Name of the collection
            query: Query to find document

        Returns:
            Dict: Found document or None
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return None

            return await self._db[collection_name].find_one(query)

        except Exception as e:
            logger.error(f"Error finding document: {str(e)}")
            return None

    async def find_many(self, collection_name: str,
                       query: Dict[str, Any],
                       sort: Optional[List[tuple]] = None,
                       limit: Optional[int] = None,
                       skip: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Find multiple documents.

        Args:
            collection_name: Name of the collection
            query: Query to find documents
            sort: Optional sort criteria
            limit: Optional limit on number of documents
            skip: Optional number of documents to skip

        Returns:
            List[Dict]: List of found documents
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return []

            cursor = self._db[collection_name].find(query)

            if sort:
                cursor = cursor.sort(sort)
            if skip:
                cursor = cursor.skip(skip)
            if limit:
                cursor = cursor.limit(limit)

            return await cursor.to_list(length=None)

        except Exception as e:
            logger.error(f"Error finding documents: {str(e)}")
            return []

    async def update_one(self, collection_name: str,
                        query: Dict[str, Any],
                        update: Dict[str, Any]) -> bool:
        """
        Update a single document.

        Args:
            collection_name: Name of the collection
            query: Query to find document
            update: Update operations

        Returns:
            bool: True if document was updated
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return False

            result = await self._db[collection_name].update_one(query, update)
            return result.modified_count > 0

        except Exception as e:
            logger.error(f"Error updating document: {str(e)}")
            return False

    async def update_many(self, collection_name: str,
                         query: Dict[str, Any],
                         update: Dict[str, Any]) -> int:
        """
        Update multiple documents.

        Args:
            collection_name: Name of the collection
            query: Query to find documents
            update: Update operations

        Returns:
            int: Number of documents updated
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return 0

            result = await self._db[collection_name].update_many(query, update)
            return result.modified_count

        except Exception as e:
            logger.error(f"Error updating documents: {str(e)}")
            return 0

    async def delete_one(self, collection_name: str,
                        query: Dict[str, Any]) -> bool:
        """
        Delete a single document.

        Args:
            collection_name: Name of the collection
            query: Query to find document

        Returns:
            bool: True if document was deleted
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return False

            result = await self._db[collection_name].delete_one(query)
            return result.deleted_count > 0

        except Exception as e:
            logger.error(f"Error deleting document: {str(e)}")
            return False

    async def delete_many(self, collection_name: str,
                         query: Dict[str, Any]) -> int:
        """
        Delete multiple documents.

        Args:
            collection_name: Name of the collection
            query: Query to find documents

        Returns:
            int: Number of documents deleted
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return 0

            result = await self._db[collection_name].delete_many(query)
            return result.deleted_count

        except Exception as e:
            logger.error(f"Error deleting documents: {str(e)}")
            return 0

    async def create_index(self, collection_name: str,
                          keys: Union[str, List[tuple]],
                          unique: bool = False) -> bool:
        """
        Create an index on a collection.

        Args:
            collection_name: Name of the collection
            keys: Index keys
            unique: Whether index should be unique

        Returns:
            bool: True if index was created
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return False

            await self._db[collection_name].create_index(keys, unique=unique)
            return True

        except Exception as e:
            logger.error(f"Error creating index: {str(e)}")
            return False

    async def drop_collection(self, collection_name: str) -> bool:
        """
        Drop a collection.

        Args:
            collection_name: Name of the collection to drop

        Returns:
            bool: True if collection was dropped
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return False

            await self._db[collection_name].drop()
            logger.info(f"Dropped collection {collection_name}")

            # Update collections count
            await self.update()
            return True

        except Exception as e:
            logger.error(f"Error dropping collection: {str(e)}")
            return False

    async def get_database_stats(self) -> Optional[Dict[str, Any]]:
        """
        Get database statistics.

        Returns:
            Dict: Database statistics or None if error
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return None

            stats = await self._db.command("dbStats")
            return stats

        except Exception as e:
            logger.error(f"Error getting database stats: {str(e)}")
            return None

    async def get_collection_stats(self, collection_name: str) -> Optional[Dict[str, Any]]:
        """
        Get collection statistics.

        Args:
            collection_name: Name of the collection

        Returns:
            Dict: Collection statistics or None if error
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return None

            stats = await self._db.command("collStats", collection_name)
            return stats

        except Exception as e:
            logger.error(f"Error getting collection stats: {str(e)}")
            return None

    async def list_collections(self) -> List[str]:
        """
        List all collections in the database.

        Returns:
            List[str]: List of collection names
        """
        try:
            if self._db is None:
                logger.error("Not connected to MongoDB")
                return []

            return await self._db.list_collection_names()

        except Exception as e:
            logger.error(f"Error listing collections: {str(e)}")
            return []

    async def handle_notification(self, subject: str, obj_data: Optional[Dict[str, Any]] = None) -> int:
        """Handle notifications from interfaces or other components."""
        try:
            if subject == "connection_request":
                if not self.is_connected():
                    return await self.connect()
                return StatusCode.SUCCESS
            elif subject == "disconnection_request":
                return await self.disconnect()
            else:
                # Call parent handler for other notifications
                return await super().handle_notification(subject, obj_data)

        except Exception as e:
            logger.error(f"Error handling notification: {str(e)}")
            return StatusCode.FAILURE
