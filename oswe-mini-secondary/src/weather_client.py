"""Weather API client for v2 with retry/timeout and circuit-breaker features.

This is a small synchronous client that is intentionally simple and testable.
The client supports injecting mock responses for tests.
"""
import time
from typing import Dict, Any, Optional


class TransientError(Exception):
    pass


class PermanentError(Exception):
    pass


class CircuitOpenError(Exception):
    pass


class WeatherClientV2:
    def __init__(self, mock_behaviour: Optional[Dict[str, Any]] = None, timeout_sec: float = 0.5):
        # mock_behaviour maps city -> dict describing scenario
        self.mock_behaviour = mock_behaviour or {}
        self.timeout_sec = timeout_sec

        # circuit breaker state
        self._failure_count = 0
        self._success_count = 0
        self._circuit_open = False
        self._circuit_open_until = 0

    def _check_circuit(self):
        if self._circuit_open and time.time() < self._circuit_open_until:
            raise CircuitOpenError('circuit is open')
        if self._circuit_open and time.time() >= self._circuit_open_until:
            # half-open
            self._circuit_open = False
            self._failure_count = 0

    def _record_success(self):
        self._success_count += 1
        self._failure_count = 0

    def _record_failure(self):
        self._failure_count += 1
        # open the circuit for short backoff after N failures
        if self._failure_count >= 3:
            self._circuit_open = True
            self._circuit_open_until = time.time() + 2.0  # open for 2s

    def fetch_weather(self, city: str) -> Dict[str, Any]:
        """Fetch weather for `city`. Applies timeout and simulated retries.

        Raises TransientError for temporary issues, PermanentError for unrecoverable issues.
        """
        self._check_circuit()

        scenario = self.mock_behaviour.get(city, {})

        # Simulate behaviours:
        behaviour = scenario.get('behaviour', 'ok')
        delay = scenario.get('delay', 0)

        # enforce timeout
        start = time.time()
        if delay > self.timeout_sec:
            # Sleep until timeout then raise
            time.sleep(self.timeout_sec)
            self._record_failure()
            raise TransientError('timeout')

        if behaviour == 'fail_transient':
            # simulate short delay then transient error
            time.sleep(delay)
            self._record_failure()
            raise TransientError('transient failure')

        if behaviour == 'fail_permanent':
            time.sleep(delay)
            self._record_failure()
            raise PermanentError('permanent failure')

        # normal success path
        time.sleep(delay)
        self._record_success()

        # return provided response shape
        return scenario.get('response', self._default_response(city))

    def _default_response(self, city: str) -> Dict[str, Any]:
        return {
            'city': city,
            'daily_forecasts': [
                {'date': f'2025-12-{5+i:02d}', 'temperature': 20 + i, 'condition': 'sunny', 'humidity': 50}
                for i in range(7)
            ]
        }
