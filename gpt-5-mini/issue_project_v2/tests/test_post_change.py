import threading
import time
import requests
import json
import uuid
from subprocess import Popen
import sys

BASE = 'http://127.0.0.1:8081'

def start_service():
    # start api as a module so relative imports work
    return Popen([sys.executable, '-u', '-m', 'src.api'])


def test_happy_path():
    p = start_service()
    time.sleep(1.0)
    rid = str(uuid.uuid4())
    r = requests.post(f'{BASE}/v2/appointments', json={"user_id": "user-1", "when_ts": 1760000000000}, headers={"X-Request-Id": rid})
    assert r.status_code == 201
    data = r.json()
    assert 'appointment_id' in data
    p.terminate()


def test_idempotency():
    p = start_service()
    time.sleep(1.0)
    idemp = 'idem-key-123'
    headers = {"X-Request-Id": str(uuid.uuid4()), "Idempotency-Key": idemp}
    r1 = requests.post(f'{BASE}/v2/appointments', json={"user_id": "user-2", "when_ts": 1760000001000}, headers=headers)
    r2 = requests.post(f'{BASE}/v2/appointments', json={"user_id": "user-2", "when_ts": 1760000001000}, headers=headers)
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json() == r2.json()
    p.terminate()


def test_outbox_processing():
    p = start_service()
    time.sleep(1.0)
    headers = {"X-Request-Id": str(uuid.uuid4())}
    r = requests.post(f'{BASE}/v2/appointments', json={"user_id": "user-3", "when_ts": 1760000002000}, headers=headers)
    assert r.status_code == 201
    # outbox should be processed quickly; check logs or simple retrieval
    time.sleep(1)
    p.terminate()


def test_concurrent_requests():
    p = start_service()
    time.sleep(1.0)
    idemp = 'concurrent-key'
    headers = {"Idempotency-Key": idemp}
    results = []
    def send():
        r = requests.post(f'{BASE}/v2/appointments', json={"user_id": "user-5", "when_ts": 1760000004000}, headers=headers)
        results.append(r.json())

    threads = [threading.Thread(target=send) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    # all should report same appointment_id
    ids = set(r.get('appointment_id') for r in results)
    assert len(ids) == 1
    p.terminate()
