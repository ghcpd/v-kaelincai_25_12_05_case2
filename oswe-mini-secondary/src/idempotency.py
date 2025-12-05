"""Simple in-memory idempotency store for request ids.

Not durable — pluggable to redis or database in real deployments.
"""
from typing import Dict, Any


class IdempotencyStore:
    def __init__(self):
        # maps request_id -> result / metadata
        self._store: Dict[str, Any] = {}

    def has(self, request_id: str) -> bool:
        return request_id in self._store

    def get(self, request_id: str):
        return self._store.get(request_id)

    def set(self, request_id: str, value: Any):
        self._store[request_id] = value

    def reset(self):
        self._store = {}
