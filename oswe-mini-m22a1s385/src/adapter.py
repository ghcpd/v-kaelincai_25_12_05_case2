"""
Adapter for external weather provider with retry/backoff and a simple in-memory circuit breaker.
"""
from typing import Dict, Any
import httpx
import time
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from collections import deque


class CircuitBreaker:
    def __init__(self, max_failures=5, reset_timeout=60):
        self.max_failures = max_failures
        self.reset_timeout = reset_timeout
        self.failures = 0
        self.opened_at = None

    def allow(self):
        if self.opened_at and (time.time() - self.opened_at) < self.reset_timeout:
            return False
        return True

    def record_success(self):
        self.failures = 0
        self.opened_at = None

    def record_failure(self):
        self.failures += 1
        if self.failures >= self.max_failures:
            self.opened_at = time.time()


class UpstreamAdapter:
    def __init__(self, base_url: str = None, circuit_breaker: CircuitBreaker = None):
        self.base_url = base_url
        self._cb = circuit_breaker or CircuitBreaker()

    # Retry on any transient Exception to allow adapter resiliency during short failures
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.5, min=0.5, max=4), retry=retry_if_exception_type(Exception))
    def fetch_weather(self, city: str) -> Dict[str, Any]:
        if not self._cb.allow():
            raise RuntimeError("Circuit breaker open")

        try:
            # For the scaffold we support base_url=None to return default mock
            if not self.base_url:
                return self._default_response(city)

            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.base_url}/weather/{city}")
                resp.raise_for_status()
                data = resp.json()

            self._cb.record_success()
            return data
        except Exception:
            self._cb.record_failure()
            raise

    def _default_response(self, city_name: str):
        return {
            "city": city_name,
            "daily_forecasts": [
                {"date": f"2025-12-{5+i:02d}", "temperature": 20 + i, "condition": "sunny", "humidity": 50}
                for i in range(7)
            ]
        }
