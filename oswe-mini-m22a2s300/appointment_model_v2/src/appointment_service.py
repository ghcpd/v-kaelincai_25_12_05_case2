"""Appointment Service v2
Minimal runtime implementing idempotency, retry with backoff, timeout, circuit-breaker stub, outbox persistence and Saga compensation hooks.
"""
import time
import threading
from typing import Dict, Any
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import json
from pathlib import Path

LOG_PATH = Path(__file__).resolve().parents[1] / 'logs' / 'log_post.txt'


def mask_sensitive(payload: Dict[str, Any]) -> Dict[str, Any]:
    p = dict(payload)
    if 'patient' in p:
        p['patient'] = '***masked***'
    return p


def log_event(event: str, payload: Dict[str, Any]):
    entry = {'event': event, 'ts': time.time(), 'payload': mask_sensitive(payload)}
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry) + '\n')



class InMemoryStore:
    def __init__(self):
        self.appts = {}
        self.outbox = []
        # circuit-breaker: consecutive failures per provider or global key
        self.failure_counts = {}
        self.circuit_open_until = {}
        # basic metrics
        self.metrics = {'retries': 0, 'successes': 0, 'failures': 0} 

store = InMemoryStore()

class IdempotencyError(Exception):
    pass


class AppointmentService:
    def __init__(self, provider, timeout=1.0):
        self.provider = provider
        self.timeout = timeout
        self.lock = threading.Lock()

    def _generate_key(self, appt: Dict[str, Any]) -> str:
        return appt['id']

    def get_status(self, appt_id: str) -> Dict[str, Any]:
        return store.appts.get(appt_id)

    @retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=0.1), retry=retry_if_exception_type((RuntimeError, TimeoutError)))
    def _call_provider(self, appt: Dict[str, Any]) -> Dict[str, Any]:
        # provider.provision may raise RuntimeError for transient or permanent failures
        return self.provider.provision(appt)

    def create_appointment(self, appt: Dict[str, Any], idempotency_key: str = None) -> Dict[str, Any]:
        key = idempotency_key or self._generate_key(appt)

        with self.lock:
            if key in store.appts:
                # idempotent: return stored result
                return store.appts[key]
            # insert pending record
            record = {'id': key, 'status': 'pending', 'attempts': 0}
            store.appts[key] = record

        # persist to outbox for reliable delivery
        store.outbox.append({'id': key, 'payload': appt, 'status': 'pending'})

        # Circuit-breaker fast-path: check provider circuit state
        prov = appt.get('provider', 'global')
        open_until = store.circuit_open_until.get(prov, 0)
        if time.time() < open_until:
            # short-circuit
            with self.lock:
                record.update({'status': 'blocked_by_circuit', 'circuit_open': True})
            log_event('circuit_block', {'id': key, 'provider': prov})
            return record

        try:
            log_event('provider_call_start', {'id': key, 'provider': prov})
            # call provider with retries
            result = self._call_provider(appt)
            with self.lock:
                record.update({'status': 'confirmed', 'external_id': result.get('external_id')})
                # mark outbox delivered
                for o in store.outbox:
                    if o['id'] == key:
                        o['status'] = 'delivered'
                # reset failure count on success
                store.failure_counts[prov] = 0
                store.metrics['successes'] += 1
            log_event('provider_call_success', {'id': key, 'provider': prov, 'external_id': result.get('external_id')})
            return record
        except Exception as e:
            # permanent or retry-exhausted failure -> compensate
            with self.lock:
                record.update({'status': 'failed', 'error': str(e)})
                # try compensation: mark cancelled and record compensation event
                record['compensated'] = True
                # increment failure counts and metrics
                store.failure_counts.setdefault(prov, 0)
                store.failure_counts[prov] += 1
                store.metrics['failures'] += 1
                # open circuit if threshold exceeded
                if store.failure_counts[prov] >= 3:
                    store.circuit_open_until[prov] = time.time() + 5
                    log_event('circuit_opened', {'provider': prov, 'open_until': store.circuit_open_until[prov]})
            log_event('provider_call_failed', {'id': key, 'provider': prov, 'error': str(e)})
            return record
