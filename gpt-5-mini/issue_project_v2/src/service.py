import threading
import time
import uuid
from dataclasses import dataclass, asdict
from typing import Dict, Any, Optional

REQUESTS: Dict[str, Dict[str, Any]] = {}
APPOINTMENTS: Dict[str, Dict[str, Any]] = {}
OUTBOX: Dict[str, Dict[str, Any]] = {}


def now_ts():
    return int(time.time() * 1000)


def generate_id():
    return str(uuid.uuid4())


@dataclass
class Appointment:
    id: str
    user_id: str
    when_ts: int
    status: str
    created_at: int
    updated_at: int


def create_appointment(user_id: str, when_ts: int, idempotency_key: Optional[str] = None):
    # Idempotency: if idempotency_key provided, reuse existing
    if idempotency_key and idempotency_key in REQUESTS:
        return REQUESTS[idempotency_key]

    appt_id = generate_id()
    now = now_ts()
    appt = Appointment(id=appt_id, user_id=user_id, when_ts=when_ts, status="scheduled", created_at=now, updated_at=now)
    APPOINTMENTS[appt_id] = asdict(appt)

    # write to outbox for downstream processing
    out_id = generate_id()
    OUTBOX[out_id] = {"type": "appointment.created", "payload": APPOINTMENTS[appt_id], "created_at": now, "processed": False}

    # store request mapping for idempotency
    if idempotency_key:
        REQUESTS[idempotency_key] = {"appointment_id": appt_id, "status": "ok"}

    return {"appointment_id": appt_id, "status": "ok"}


def get_appointment(appt_id: str):
    return APPOINTMENTS.get(appt_id)


def run_outbox_processor(stop_event: threading.Event, interval: float = 0.5):
    while not stop_event.is_set():
        keys = [k for k, v in OUTBOX.items() if not v.get("processed")]
        for k in keys:
            # simulate send
            OUTBOX[k]["processed"] = True
            OUTBOX[k]["sent_at"] = now_ts()
        time.sleep(interval)
