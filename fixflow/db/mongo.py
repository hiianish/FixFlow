from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, MongoClient

from ..domain import utcnow_iso

COLLECTIONS = ("call_transcripts", "extracted_details", "decision_logs", "agent_runs")

def to_jsonable(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat(timespec="seconds") if value.tzinfo else value.isoformat(timespec="seconds")
    if isinstance(value, dict):
        return {k: to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    return value

class MongoStore:
    def __init__(self, uri: str, db_name: str):
        self.client = MongoClient(uri, serverSelectionTimeoutMS=5000, tz_aware=True)
        self.db = self.client[db_name]

    def ping(self) -> bool:
        try:
            self.client.admin.command("ping")
            return True
        except Exception:
            return False

    def reset(self) -> None:
        for name in self.db.list_collection_names():
            self.db.drop_collection(name)

    def ensure_indexes(self) -> None:
        self.db.call_transcripts.create_index([("run_id", ASCENDING), ("visit_id", ASCENDING)])
        self.db.extracted_details.create_index([("run_id", ASCENDING), ("visit_id", ASCENDING)])
        self.db.decision_logs.create_index([("run_id", ASCENDING), ("visit_id", ASCENDING)])
        self.db.decision_logs.create_index([("human_handoff", ASCENDING), ("priority_rank", ASCENDING)])
        self.db.agent_runs.create_index([("run_id", ASCENDING)], unique=True)

    def close(self) -> None:
        self.client.close()

    def save_transcript(self, doc: dict[str, Any]) -> str:
        doc = dict(doc)
        doc.setdefault("created_at", datetime.now(timezone.utc))
        return str(self.db.call_transcripts.insert_one(doc).inserted_id)

    def save_extraction(self, doc: dict[str, Any]) -> str:
        doc = dict(doc)
        doc.setdefault("created_at", datetime.now(timezone.utc))
        return str(self.db.extracted_details.insert_one(doc).inserted_id)

    def save_decision_logs(self, docs: list[dict[str, Any]]) -> list[str]:
        if not docs:
            return []
        now = datetime.now(timezone.utc)
        stamped = []
        for doc in docs:
            d = dict(doc)
            d.setdefault("created_at", now)
            d.setdefault("run_id", None)
            stamped.append(d)
        return [str(i) for i in self.db.decision_logs.insert_many(stamped).inserted_ids]

    def save_agent_run(self, doc: dict[str, Any]) -> str:
        doc = dict(doc)
        doc.setdefault("created_at", datetime.now(timezone.utc))
        self.db.agent_runs.replace_one({"run_id": doc["run_id"]}, doc, upsert=True)
        return doc["run_id"]

    def human_handoff_cases(self, run_id: str | None = None) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"human_handoff": True}
        if run_id:
            query["run_id"] = run_id
        docs = self.db.decision_logs.find(
            query,
            {
                "_id": 0, "visit_id": 1, "customer_id": 1, "customer_name": 1, "action": 1,
                "human_priority": 1, "reason": 1, "call_outcome": 1,
            },
        ).sort([("priority_rank", ASCENDING), ("visit_id", ASCENDING)])
        return [to_jsonable(d) for d in docs]

    def find(
        self,
        collection: str,
        query: dict[str, Any] | None = None,
        *,
        limit: int = 50,
        sort: list[tuple[str, int]] | None = None,
    ) -> list[dict[str, Any]]:
        cursor = self.db[collection].find(query or {}, {"_id": 0})
        if sort:
            cursor = cursor.sort(sort)
        if limit:
            cursor = cursor.limit(limit)
        return [to_jsonable(d) for d in cursor]

    def find_one(self, collection: str, query: dict[str, Any]) -> dict[str, Any] | None:
        return to_jsonable(self.db[collection].find_one(query, {"_id": 0}))

    def count(self, collection: str, query: dict[str, Any] | None = None) -> int:
        return int(self.db[collection].count_documents(query or {}))

    def collection_names(self) -> list[str]:
        return sorted(self.db.list_collection_names())
