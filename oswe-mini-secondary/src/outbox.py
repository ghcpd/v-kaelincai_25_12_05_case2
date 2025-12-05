"""Simple in-memory outbox for durable event delivery simulation.

During processing, events can be appended to the outbox. A background worker (or tests)
can drain the outbox and deliver events. This helps demonstrate eventual consistency.
"""
from typing import List, Dict, Any


class Outbox:
    def __init__(self):
        self._events: List[Dict[str, Any]] = []

    def append(self, event: Dict[str, Any]):
        self._events.append(event)

    def drain(self) -> List[Dict[str, Any]]:
        events = list(self._events)
        self._events = []
        return events

    def peek(self) -> List[Dict[str, Any]]:
        return list(self._events)

    def reset(self):
        self._events = []
