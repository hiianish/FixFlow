from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .db.mongo import MongoStore
from .db.postgres import PostgresStore
from .rag import RAGService

@dataclass
class AppContext:
    settings: Settings
    store: PostgresStore
    mongo: MongoStore
    rag: RAGService
