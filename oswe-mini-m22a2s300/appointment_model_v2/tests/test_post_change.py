import pytest
import time
import json
from src.appointment_service import AppointmentService, store
from mocks.mock_appointment_api import MockAppointmentProvider


from pathlib import Path

def load_test_data(path):
    base = Path(__file__).resolve().parent.parent
    p = base / path
    with open(p, 'r', encoding='utf-8') as f:
        return json.load(f)


def setup_service():
    provider = MockAppointmentProvider()
    svc = AppointmentService(provider)
    # Reset store
    store.appts.clear()
    store.outbox.clear()
    store.failure_counts.clear()
    store.circuit_open_until.clear()
    store.metrics = {'retries': 0, 'successes': 0, 'failures': 0}
    return svc, provider


def test_healthy_path():
    svc, provider = setup_service()
    data = load_test_data('data/test_data.json')
    appt = next(a for a in data if a['id'] == 'appt-normal-1')

    result = svc.create_appointment(appt)
    assert result['status'] == 'confirmed'
    assert svc.get_status(appt['id'])['status'] == 'confirmed'


def test_idempotency_same_key_returns_same_result():
    svc, provider = setup_service()
    data = load_test_data('data/test_data.json')
    appt = next(a for a in data if a['id'] == 'appt-idempotent')

    r1 = svc.create_appointment(appt, idempotency_key='key-1')
    r2 = svc.create_appointment(appt, idempotency_key='key-1')
    assert r1 is r2 or r1['id'] == r2['id']


def test_retry_with_backoff_succeeds_after_transient():
    svc, provider = setup_service()
    data = load_test_data('data/test_data.json')
    appt = next(a for a in data if a['id'] == 'appt-transient-failure')

    result = svc.create_appointment(appt)
    assert result['status'] == 'confirmed'
    assert any(o['id'] == appt['id'] and o['status'] == 'delivered' for o in store.outbox)
    # Ensure provider was called multiple times due to transient failures
    assert provider.calls.get(appt['id'], 0) >= 3


def test_compensation_on_permanent_failure():
    svc, provider = setup_service()
    data = load_test_data('data/test_data.json')
    appt = next(a for a in data if a['id'] == 'appt-downstream-fail')

    result = svc.create_appointment(appt)
    assert result['status'] == 'failed'
    assert result.get('compensated') is True


def test_timeout_triggers_retry_and_succeeds():
    svc, provider = setup_service()
    data = load_test_data('data/test_data.json')
    appt = next(a for a in data if a['id'] == 'appt-timeout')

    result = svc.create_appointment(appt)
    assert result['status'] == 'confirmed'
    # provider should have been called multiple times due to timeouts
    assert provider.calls.get(appt['id'], 0) >= 3


def test_circuit_breaker_opens_and_blocks():
    svc, provider = setup_service()
    data = load_test_data('data/test_data.json')
    appt = next(a for a in data if a['id'] == 'appt-downstream-fail')

    # Trigger failures across different appointment IDs to open circuit
    for i in range(3):
        appt_i = dict(appt)
        appt_i['id'] = f"{appt['id']}-{i}"
        r = svc.create_appointment(appt_i)
        assert r['status'] == 'failed'

    # Now circuit should block further calls for same provider
    appt_new = dict(appt)
    appt_new['id'] = f"{appt['id']}-blocked"
    r2 = svc.create_appointment(appt_new)
    assert r2['status'] == 'blocked_by_circuit' or r2.get('circuit_open') is True


def test_outbox_and_reconciliation():
    svc, provider = setup_service()
    data = load_test_data('data/test_data.json')
    # Create a normal appointment
    appt = next(a for a in data if a['id'] == 'appt-normal-1')
    result = svc.create_appointment(appt)
    # Outbox has a delivered entry
    assert any(o['id'] == appt['id'] for o in store.outbox)
    delivered = [o for o in store.outbox if o['id'] == appt['id'] and o['status'] == 'delivered']
    assert len(delivered) == 1
