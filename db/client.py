from __future__ import annotations

from threading import Lock
from typing import Optional

from pymongo import MongoClient
from pymongo.database import Database


class MongoClientManager:
    """Thread-safe singleton PyMongo client manager for SlotPulse."""

    _client: Optional[MongoClient] = None
    _uri: Optional[str] = None
    _lock: Lock = Lock()

    @classmethod
    def get_client(cls, mongo_uri: str) -> MongoClient:
        if not mongo_uri:
            raise ValueError("MONGO_URI must be a non-empty string")

        if cls._client is not None and cls._uri == mongo_uri:
            return cls._client

        with cls._lock:
            if cls._client is not None and cls._uri == mongo_uri:
                return cls._client
            if cls._client is not None and cls._uri != mongo_uri:
                cls._client.close()
                cls._client = None

            cls._client = MongoClient(
                mongo_uri,
                serverSelectionTimeoutMS=5000,
                connectTimeoutMS=5000,
                retryWrites=True,
            )
            cls._uri = mongo_uri
            return cls._client

    @classmethod
    def get_db(cls, mongo_uri: str, db_name: str) -> Database:
        if not db_name:
            raise ValueError("DB_NAME must be a non-empty string")
        return cls.get_client(mongo_uri)[db_name]

    @classmethod
    def close(cls) -> None:
        with cls._lock:
            if cls._client is not None:
                cls._client.close()
                cls._client = None
                cls._uri = None