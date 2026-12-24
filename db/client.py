from pymongo import MongoClient
from pymongo.database import Database


class MongoClientManager:
    """Manages a single PyMongo client instance for SlotPulse."""

    _client: MongoClient | None = None

    @classmethod
    def get_client(cls, mongo_uri: str) -> MongoClient:
        if cls._client is None:
            cls._client = MongoClient(mongo_uri)
        return cls._client

    @classmethod
    def get_db(cls, mongo_uri: str, db_name: str) -> Database:
        return cls.get_client(mongo_uri)[db_name]

    @classmethod
    def close(cls) -> None:
        if cls._client is not None:
            cls._client.close()
            cls._client = None