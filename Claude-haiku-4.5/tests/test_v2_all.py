"""
Comprehensive Integration Tests for Weather Service v2
Tests all resilience patterns: null handling, retry, circuit breaker, idempotency
"""
import unittest
import sys
import os
import json
import time

# Setup paths
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from mocks.mock_scenarios import (
    SuccessScenario, NullTemperatureScenario, PartialDataScenario,
    CombinedDegradationScenario, TransientFailureScenario,
    PersistentFailureScenario, MockAPIWithScenarios
)
from src.v2.weather_service_v2 import WeatherServiceV2
from src.v2.structured_logger import StructuredLogger
from src.v2.circuit_breaker import CircuitBreaker, CircuitBreakerOpenException


class TestWeatherServiceV2(unittest.TestCase):
    """Test suite for v2 weather service"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.mock_api = MockAPIWithScenarios()
        self.logger = StructuredLogger("test_logger")
        self.service = WeatherServiceV2(self.mock_api, self.logger)
    
    def tearDown(self):
        """Clean up after tests"""
        self.service.circuit_breaker.reset()
        self.service.idempotency_cache.clear()
    
    # ============ Test 1: Happy Path ============
    
    def test_01_happy_path_full_7day_forecast(self):
        """
        Test 1: Happy Path - Full 7-Day Data Available
        Expected: Status 200, all 7 days with valid temperatures
        """
        self.mock_api.register_scenario('NewYork', SuccessScenario('success'))
        
        response, status = self.service.get_forecast('NewYork', days=7)
        
        self.assertEqual(status, 200, f"Expected 200 but got {status}")
        self.assertEqual(response['status'], 'success')
        self.assertEqual(response['city'], 'NewYork')
        self.assertEqual(len(response['forecast']), 7)
        self.assertFalse(response['data_quality']['partial_data'])
        self.assertEqual(response['data_quality']['warnings'], [])
        
        # Verify all days have temperatures
        for day in response['forecast']:
            self.assertIsNotNone(day['temperature_c'])
            self.assertIsNotNone(day['temperature_f'])
            self.assertTrue(day['available'])
        
        # Verify metadata
        self.assertEqual(response['metadata']['retry_attempts'], 0)
        self.assertFalse(response['metadata']['cache_hit'])
        self.assertGreater(response['metadata']['latency_ms'], 0)
        
        print("\n✓ Test 1 PASSED: Happy path works correctly")
    
    # ============ Test 2: Null Temperature Handling ============
    
    def test_02_null_temperature_handling(self):
        """
        Test 2: Null Temperature Handling (Bug #1)
        Expected: Status 206, days with null temps marked as unavailable
        """
        self.mock_api.register_scenario('Springfield', NullTemperatureScenario('null_temp'))
        
        response, status = self.service.get_forecast('Springfield', days=7)
        
        self.assertEqual(status, 206, f"Expected 206 Partial but got {status}")
        self.assertEqual(response['status'], 'partial')
        self.assertTrue(response['data_quality']['partial_data'])
        self.assertEqual(response['data_quality']['null_values'], 2)
        
        # Check warnings
        self.assertTrue(any('temperature unavailable' in w for w in response['data_quality']['warnings']))
        
        # Verify days structure
        self.assertEqual(len(response['forecast']), 7)
        self.assertFalse(response['forecast'][0]['available'])  # Day 0 null
        self.assertIsNone(response['forecast'][0]['temperature_c'])
        self.assertIsNone(response['forecast'][0]['temperature_f'])
        
        self.assertTrue(response['forecast'][2]['available'])  # Day 2 valid
        self.assertIsNotNone(response['forecast'][2]['temperature_c'])
        
        print("\n✓ Test 2 PASSED: Null temperature handled gracefully")
    
    # ============ Test 3: Partial Data (Insufficient Days) ============
    
    def test_03_partial_data_insufficient_days(self):
        """
        Test 3: Insufficient Data Handling (Bug #2)
        Expected: Status 206, only 5 days returned (not 7 requested)
        """
        self.mock_api.register_scenario('Seattle', PartialDataScenario('partial'))
        
        response, status = self.service.get_forecast('Seattle', days=7)
        
        self.assertEqual(status, 206, f"Expected 206 Partial but got {status}")
        self.assertEqual(response['status'], 'partial')
        self.assertTrue(response['data_quality']['partial_data'])
        self.assertEqual(response['data_quality']['days_available'], 5)
        self.assertEqual(response['data_quality']['days_returned'], 5)
        self.assertEqual(len(response['forecast']), 5)
        
        # Check warning
        self.assertTrue(any('only 5 available' in w for w in response['data_quality']['warnings']))
        
        # All returned days should be available
        for day in response['forecast']:
            self.assertTrue(day['available'])
            self.assertIsNotNone(day['temperature_c'])
        
        print("\n✓ Test 3 PASSED: Partial data handled gracefully (no IndexError)")
    
    # ============ Test 4: Retry with Backoff ============
    
    def test_04_retry_with_exponential_backoff(self):
        """
        Test 4: Transient Failure & Retry
        Expected: Succeeds after retries, status 200, retry_attempts=2
        """
        self.mock_api.register_scenario('Denver', TransientFailureScenario('transient', fail_count=2))
        
        start_time = time.time()
        response, status = self.service.get_forecast('Denver', days=7)
        elapsed_ms = (time.time() - start_time) * 1000
        
        self.assertEqual(status, 200)
        self.assertEqual(response['status'], 'success')
        self.assertEqual(response['metadata']['retry_attempts'], 2)
        
        # Verify latency includes retry delays (should be > 200ms due to backoff delays)
        self.assertGreater(elapsed_ms, 200, "Latency should include retry delays")
        self.assertLess(elapsed_ms, 10000, "Total timeout should prevent excessive waits")
        
        # Verify mock API was called 3 times (2 failures + 1 success)
        stats = self.mock_api.get_call_stats()
        self.assertEqual(stats['Denver'], 3)
        
        print(f"\n✓ Test 4 PASSED: Retry with backoff works (elapsed: {elapsed_ms:.0f}ms)")
    
    # ============ Test 5: Circuit Breaker ============
    
    def test_05_circuit_breaker_fail_fast(self):
        """
        Test 5: Circuit Breaker - Fail-Fast on Persistent Failures
        Expected: After 5 failures, circuit OPEN, 6th request returns 503 immediately
        """
        self.mock_api.register_scenario('Boston', PersistentFailureScenario('persistent'))
        
        # Make 5 requests (all fail) - circuit opens during/after 5th
        statuses = []
        for i in range(5):
            response, status = self.service.get_forecast('Boston', days=7)
            statuses.append(status)
            # First 4 should return 500, 5th might return 503 if circuit opens
            self.assertIn(status, [500, 503], f"Request {i+1}: Expected 500 or 503, got {status}")
        
        # Verify circuit is OPEN
        self.assertTrue(self.service.circuit_breaker.is_open, "Circuit should be OPEN after failures")
        
        # 6th request should fail fast with 503
        start_time = time.time()
        response, status = self.service.get_forecast('Boston', days=7)
        elapsed_ms = (time.time() - start_time) * 1000
        
        self.assertEqual(status, 503, f"Expected 503 but got {status}")
        self.assertEqual(response['error_code'], 'CIRCUIT_BREAKER_OPEN')
        self.assertLess(elapsed_ms, 100, "Circuit open should fast-fail (< 100ms)")
        
        print(f"\n✓ Test 5 PASSED: Circuit breaker prevents cascading failures (elapsed: {elapsed_ms:.1f}ms)")
    
    # ============ Test 6: Idempotency ============
    
    def test_06_idempotency_deduplication(self):
        """
        Test 6: Idempotency - Duplicate Request Deduplication
        Expected: 2nd request with same idempotency key returns cached response
        """
        self.mock_api.register_scenario('Phoenix', SuccessScenario('success'))
        
        idempotency_key = 'test-idempotent-abc123'
        
        # First request
        response1, status1 = self.service.get_forecast('Phoenix', days=7, idempotency_key=idempotency_key)
        self.assertEqual(status1, 200)
        self.assertFalse(response1['metadata']['cache_hit'])
        
        # Second request with same idempotency key
        start_time = time.time()
        response2, status2 = self.service.get_forecast('Phoenix', days=7, idempotency_key=idempotency_key)
        elapsed_ms = (time.time() - start_time) * 1000
        
        self.assertEqual(status2, 200)
        self.assertTrue(response2['metadata']['cache_hit'])
        self.assertLess(elapsed_ms, 50, "Cache hit should be fast (< 50ms)")
        
        # Verify responses are identical
        self.assertEqual(response1['forecast'], response2['forecast'])
        self.assertEqual(response1['request_id'], response2['request_id'])
        
        # Verify API was called only once
        stats = self.mock_api.get_call_stats()
        self.assertEqual(stats['Phoenix'], 1, "API should be called only once (cached)")
        
        print(f"\n✓ Test 6 PASSED: Idempotency deduplication works (2nd call: {elapsed_ms:.1f}ms)")
    
    # ============ Test 7: Combined Failures ============
    
    def test_07_combined_bugs_null_and_partial(self):
        """
        Test 7: Combined Bugs - Null Temperature + Insufficient Days
        Expected: Status 206 with both types of degradation noted
        """
        self.mock_api.register_scenario('Austin', CombinedDegradationScenario('combined'))
        
        response, status = self.service.get_forecast('Austin', days=7)
        
        self.assertEqual(status, 206)
        self.assertEqual(response['status'], 'partial')
        self.assertTrue(response['data_quality']['partial_data'])
        
        # Both types of degradation should be noted
        self.assertEqual(response['data_quality']['null_values'], 2)
        self.assertEqual(response['data_quality']['days_available'], 5)
        self.assertGreaterEqual(len(response['data_quality']['warnings']), 2)
        
        # Verify structure
        self.assertEqual(len(response['forecast']), 5)
        self.assertFalse(response['forecast'][0]['available'])  # Null temp
        self.assertTrue(response['forecast'][2]['available'])   # Valid
        
        print("\n✓ Test 7 PASSED: Combined failures handled gracefully")


class TestCircuitBreaker(unittest.TestCase):
    """Test circuit breaker independently"""
    
    def test_circuit_breaker_state_transitions(self):
        """Verify circuit breaker state machine"""
        cb = CircuitBreaker(failure_threshold=3, recovery_timeout_s=1)
        
        # Initial state
        self.assertTrue(cb.is_closed)
        
        # Record failures
        cb.record_failure()
        cb.record_failure()
        self.assertTrue(cb.is_closed, "Should stay closed until threshold")
        
        cb.record_failure()
        self.assertTrue(cb.is_open, "Should open after threshold reached")
        
        # Record success in half-open (should return to closed)
        time.sleep(1.1)  # Wait for recovery timeout
        self.assertTrue(cb.is_half_open, "Should transition to half-open after timeout")
        cb.record_success()
        self.assertTrue(cb.is_closed, "Should return to closed after success")
        
        print("\n✓ Circuit breaker state transitions correct")


class TestIdempotencyCache(unittest.TestCase):
    """Test idempotency cache independently"""
    
    def test_cache_hit_and_miss(self):
        """Verify cache hit/miss behavior"""
        from src.v2.idempotency_cache import IdempotencyCache
        
        cache = IdempotencyCache(default_ttl_seconds=2)
        
        # Put value
        cache.put('key1', {'data': 'value1'})
        
        # Cache hit
        result = cache.get('key1')
        self.assertEqual(result, {'data': 'value1'})
        self.assertEqual(cache.stats['hits'], 1)
        
        # Cache miss (different key)
        result = cache.get('key2')
        self.assertIsNone(result)
        self.assertEqual(cache.stats['misses'], 1)
        
        # TTL expiration
        time.sleep(2.1)
        result = cache.get('key1')
        self.assertIsNone(result)
        self.assertEqual(cache.stats['evictions'], 1)
        
        print("\n✓ Idempotency cache works correctly")


if __name__ == '__main__':
    # Run tests
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    
    # Add test classes
    suite.addTests(loader.loadTestsFromTestCase(TestWeatherServiceV2))
    suite.addTests(loader.loadTestsFromTestCase(TestCircuitBreaker))
    suite.addTests(loader.loadTestsFromTestCase(TestIdempotencyCache))
    
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    # Exit with error code if tests failed
    sys.exit(0 if result.wasSuccessful() else 1)

