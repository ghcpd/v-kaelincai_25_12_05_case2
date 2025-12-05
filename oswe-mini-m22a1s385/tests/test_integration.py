import pytest
from src.adapter import UpstreamAdapter, CircuitBreaker
from src.service_v2 import ForecastServiceV2


def test_null_temperature_handling():
    adapter = UpstreamAdapter()
    adapter.mock = True
    adapter._default_response = lambda city: {
        "city": city,
        "daily_forecasts": [
            {"date": "2025-12-05", "temperature": None, "condition": "unknown", "humidity": 0}
        ]
    }

    svc = ForecastServiceV2(adapter)
    res = svc.get_forecast("Springfield", 1, request_id="r1")
    assert res["available_days"] == 1
    assert res["forecast"][0]["temperature_c"] is None
    assert res["status"] == "partial"


def test_insufficient_days_handling():
    adapter = UpstreamAdapter()
    adapter._default_response = lambda city: {
        "city": city,
        "daily_forecasts": [
            {"date": "2025-12-05", "temperature": 20, "condition": "sunny", "humidity": 50}
        ]
    }

    svc = ForecastServiceV2(adapter)
    res = svc.get_forecast("Springfield", 7, request_id="r2")
    assert res["available_days"] == 1
    assert "only 1 days available" in res["warnings"][0]


def test_idempotency_key_behavior():
    # For reads, idempotency returns same request_id if provided
    adapter = UpstreamAdapter()
    svc = ForecastServiceV2(adapter)
    r1 = svc.get_forecast("Springfield", 1, request_id="abc123")
    r2 = svc.get_forecast("Springfield", 1, request_id="abc123")
    assert r1["request_id"] == r2["request_id"]


def test_circuit_breaker_opens_on_failures(monkeypatch):
    cb = CircuitBreaker(max_failures=2, reset_timeout=2)
    adapter = UpstreamAdapter(circuit_breaker=cb)

    # Simulate failing fetch by patching base_url case to raise
    def failing_fetch(city):
        raise Exception("upstream failure")

    adapter._default_response = failing_fetch

    svc = ForecastServiceV2(adapter)
    with pytest.raises(Exception):
        svc.get_forecast("X", 1)
    with pytest.raises(Exception):
        svc.get_forecast("X", 1)
    # Circuit should now be open
    assert not cb.allow()


@pytest.mark.parametrize("attempts", [1, 2, 3])
def test_retry_backoff(monkeypatch, attempts):
    cb = CircuitBreaker(max_failures=10)
    adapter = UpstreamAdapter(circuit_breaker=cb)
    calls = {"count":0}

    def flaky(city):
        calls["count"] +=1
        if calls["count"] < 3:
            raise Exception("transient")
        return {"city":city, "daily_forecasts":[{"date":"2025-12-05","temperature":20}]}

    adapter._default_response = flaky
    svc = ForecastServiceV2(adapter)
    res = svc.get_forecast("X", 1)
    assert res["available_days"] == 1

