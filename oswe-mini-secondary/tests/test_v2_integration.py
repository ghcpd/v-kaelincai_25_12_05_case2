import json
import os
import time

import pytest

from src.weather_client import WeatherClientV2, TransientError, CircuitOpenError
from src.service import WeatherServiceV2, ProcessingError
from src.idempotency import IdempotencyStore
from src.outbox import Outbox


DATA_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'test_data.json')
with open(DATA_PATH, 'r', encoding='utf-8') as f:
    test_behaviours = json.load(f)


def make_client_for(city, timeout=0.5):
    return WeatherClientV2({city: test_behaviours[city]}, timeout_sec=timeout)


def test_healthy_path_newyork():
    client = make_client_for('NewYork')
    svc = WeatherServiceV2(client)

    res = svc.get_forecast('NewYork', days=7)
    assert res['city'] == 'NewYork'
    assert res['status'] == 'success'
    assert len(res['forecast']) == 7


def test_null_temperature_handled():
    client = make_client_for('Springfield')
    svc = WeatherServiceV2(client)

    res = svc.get_forecast('Springfield', days=7)
    # Should not raise; null temperatures handled gracefully
    assert res['city'] == 'Springfield'
    assert res['available_days'] == 5
    # temperature_f for days with temperature None should be None
    assert res['forecast'][0]['temperature_c'] is None
    assert res['forecast'][0]['temperature_f'] is None


def test_short_days_returns_partial():
    client = make_client_for('ShortDays')
    svc = WeatherServiceV2(client)

    res = svc.get_forecast('ShortDays', days=5)
    assert res['available_days'] == 2
    assert len(res['forecast']) == 2


def test_idempotency_prevents_double_events():
    client = make_client_for('NewYork')
    idemp = IdempotencyStore()
    out = Outbox()
    svc = WeatherServiceV2(client, idemp, out)

    key = 'idem-1'
    # first call generates event
    r1 = svc.get_forecast('NewYork', days=7, idempotency_key=key)
    events1 = out.peek()
    assert len(events1) == 1

    # second call with same idempotency key should retrieve cached result and not append another event
    r2 = svc.get_forecast('NewYork', days=7, idempotency_key=key)
    events2 = out.peek()
    assert len(events2) == 1
    assert r1 == r2


def test_circuit_breaker_opens_on_repeated_transient_failures():
    client = make_client_for('FlakyTransient', timeout=0.5)

    # call 3 times to reach failure threshold (client increments failure count)
    for i in range(3):
        with pytest.raises(ProcessingError):
            svc = WeatherServiceV2(client)
            svc.get_forecast('FlakyTransient', days=1)

    # Next call should fail fast due to circuit opened
    with pytest.raises(ProcessingError):
        svc = WeatherServiceV2(client)
        svc.get_forecast('FlakyTransient')


def test_timeout_behavior_results_in_processing_error():
    client = make_client_for('Delayed', timeout=0.2)
    svc = WeatherServiceV2(client)

    with pytest.raises(ProcessingError):
        svc.get_forecast('Delayed', days=1)
