"""
Weather Service v2 - Greenfield Implementation
Implements resilient weather forecast service with:
- Null/partial data handling
- Retry with exponential backoff
- Circuit breaker pattern
- Idempotency keys
- Structured logging
- Unified state machine
"""
import uuid
import time
from typing import Dict, List, Any, Optional, Tuple
from enum import Enum
import sys
import os

# Make relative imports work
try:
    from .circuit_breaker import CircuitBreaker, CircuitBreakerOpenException
    from .retry_handler import RetryHandler, RetryConfig, TransientHTTPError, RetryResult
    from .idempotency_cache import IdempotencyCache
    from .structured_logger import StructuredLogger, CorrelationIDFilter
except (ImportError, ValueError):
    # Fallback for non-package imports
    sys.path.insert(0, os.path.dirname(__file__))
    from circuit_breaker import CircuitBreaker, CircuitBreakerOpenException
    from retry_handler import RetryHandler, RetryConfig, TransientHTTPError, RetryResult
    from idempotency_cache import IdempotencyCache
    from structured_logger import StructuredLogger, CorrelationIDFilter


class ForecastState(Enum):
    """Lifecycle states for forecast processing"""
    INIT = "INIT"
    FETCHING = "FETCHING"
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    TRANSFORMING = "TRANSFORMING"
    STORING_CACHE = "STORING_CACHE"
    COMPLETED = "COMPLETED"


class WeatherServiceV2:
    """
    v2 Weather Forecast Service with comprehensive resilience
    """
    
    def __init__(self, api_client, logger: Optional[StructuredLogger] = None):
        """
        Initialize v2 weather service
        
        Args:
            api_client: External weather API client
            logger: Structured logger instance
        """
        self.api_client = api_client
        self.logger = logger or StructuredLogger("weather_api_v2")
        
        # Resilience components
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            recovery_timeout_s=30,
            expected_exception=Exception
        )
        
        self.retry_config = RetryConfig(
            max_attempts=5,
            base_delay_ms=100,
            max_delay_ms=5000,
            backoff_multiplier=2.0,
            jitter_factor=0.2,
            timeout_per_attempt_s=3.0,
            total_timeout_s=10.0,
            retryable_exceptions=(Exception,)
        )
        
        self.retry_handler = RetryHandler(self.retry_config)
        self.idempotency_cache = IdempotencyCache(default_ttl_seconds=600)
    
    def get_forecast(self, city_name: str, days: int = 7, 
                    idempotency_key: Optional[str] = None,
                    correlation_id: Optional[str] = None) -> Tuple[Dict[str, Any], int]:
        """
        Get weather forecast for a city with full resilience
        
        Args:
            city_name: Name of the city
            days: Number of days to forecast (1-14)
            idempotency_key: Unique request identifier for deduplication
            correlation_id: Request correlation ID for tracing
            
        Returns:
            Tuple of (response_dict, http_status_code)
            - 200: Full data available
            - 206: Partial data (some null/missing)
            - 503: Service unavailable (circuit open)
        """
        # Initialize
        correlation_id = correlation_id or str(uuid.uuid4())
        idempotency_key = idempotency_key or f"{city_name}_{days}_{int(time.time() * 1000)}"
        CorrelationIDFilter.set_correlation_id(correlation_id)
        
        start_time = time.time()
        state = ForecastState.INIT
        retry_attempts = 0
        warnings: List[str] = []
        cache_hit = False
        
        try:
            # Log request start
            self.logger.log_request_start(
                correlation_id, city_name, days, "GET", f"/api/v2/weather/{city_name}"
            )
            
            # Normalize inputs
            state = ForecastState.FETCHING
            days = max(1, min(14, days))  # Clamp to 1-14 days
            
            # Check idempotency cache
            cache_key = f"{idempotency_key}:{city_name}:{days}"
            cached_response = self.idempotency_cache.get(cache_key)
            
            if cached_response:
                self.logger.log_cache_lookup(correlation_id, cache_key, True)
                cache_hit = True
                return self._build_cached_response(cached_response), 200
            
            self.logger.log_cache_lookup(correlation_id, cache_key, False)
            
            # Check circuit breaker
            if self.circuit_breaker.is_open:
                return self._build_circuit_open_response(correlation_id), 503
            
            # Fetch external API with retry
            raw_data, retry_attempts = self._fetch_with_retry(
                city_name, correlation_id
            )
            
            # Transform data
            state = ForecastState.TRANSFORMING
            forecast_data, data_quality = self._process_forecast(
                raw_data, days, warnings
            )
            
            # Store in cache
            state = ForecastState.STORING_CACHE
            response_body = {
                "status": "partial" if data_quality["partial_data"] else "success",
                "city": city_name,
                "request_id": correlation_id,
                "forecast": forecast_data,
                "data_quality": data_quality,
                "metadata": {
                    "timestamp": self._iso_timestamp(),
                    "latency_ms": round((time.time() - start_time) * 1000, 2),
                    "retry_attempts": retry_attempts,
                    "cache_hit": cache_hit,
                }
            }
            
            self.idempotency_cache.put(cache_key, response_body, ttl_seconds=600)
            
            # Determine HTTP status
            state = ForecastState.COMPLETED
            http_status = 206 if data_quality["partial_data"] else 200
            
            # Log completion
            self.logger.log_request_complete(
                correlation_id, city_name, days, http_status, retry_attempts,
                (time.time() - start_time) * 1000,
                data_quality["partial_data"], warnings, data_quality
            )
            
            return response_body, http_status
        
        except CircuitBreakerOpenException:
            self.logger.log_error(
                correlation_id, "circuit_breaker_open",
                "Circuit breaker is open", "CircuitBreakerOpenException"
            )
            return self._build_circuit_open_response(correlation_id), 503
        
        except Exception as e:
            self.logger.log_error(
                correlation_id, "request_failed",
                str(e), type(e).__name__,
                {"state": state.value, "retry_attempts": retry_attempts}
            )
            
            # Record failure in circuit breaker
            self.circuit_breaker.record_failure()
            
            return {
                "status": "failed",
                "error_code": "SERVICE_ERROR",
                "message": "Weather service encountered an error",
                "request_id": correlation_id,
                "metadata": {
                    "timestamp": self._iso_timestamp(),
                    "latency_ms": round((time.time() - start_time) * 1000, 2),
                }
            }, 500
    
    def _fetch_with_retry(self, city_name: str, correlation_id: str) -> Tuple[Dict[str, Any], int]:
        """
        Fetch external API with retry logic
        
        Returns:
            Tuple of (raw_data, retry_attempts)
        """
        retry_attempts = 0
        
        def fetch_attempt():
            nonlocal retry_attempts
            attempt_num = retry_attempts
            self.logger.log_external_api_attempt(correlation_id, attempt_num, 
                                               self.retry_config.max_attempts)
            
            attempt_start = time.time()
            try:
                data = self.api_client.fetch_weather(city_name)
                latency = (time.time() - attempt_start) * 1000
                self.logger.log_external_api_result(correlation_id, attempt_num, 200, latency)
                
                # Record success in circuit breaker
                self.circuit_breaker.record_success()
                
                return data
            
            except Exception as e:
                latency = (time.time() - attempt_start) * 1000
                self.logger.log_external_api_result(
                    correlation_id, attempt_num, 500, latency, str(e)
                )
                
                # Record failure
                self.circuit_breaker.record_failure()
                raise
        
        try:
            result, retry_info = self.retry_handler.execute(fetch_attempt)
            retry_attempts = retry_info.attempt_count - 1 if hasattr(retry_info, 'attempt_count') else 0
            
            # Log retry delays if available
            if hasattr(retry_info, 'delays_ms'):
                for i, delay_ms in enumerate(retry_info.delays_ms):
                    self.logger.log_retry_delay(correlation_id, int(delay_ms), i)
            
            return result, retry_attempts
        
        except Exception:
            # If circuit is still open, raise
            if self.circuit_breaker.is_open:
                raise CircuitBreakerOpenException("Circuit breaker is open")
            raise
    
    def _process_forecast(self, raw_data: Dict[str, Any], days: int, 
                         warnings: List[str]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Process raw API data into forecast format
        
        Gracefully handles:
        - Null temperature values
        - Missing days
        - Invalid data
        
        Returns:
            Tuple of (forecast_list, data_quality_dict)
        """
        forecasts = raw_data.get("daily_forecasts", [])
        processed = []
        
        null_count = 0
        available_days = len(forecasts)
        
        # Process available days (up to requested)
        for i in range(min(days, len(forecasts))):
            day_data = forecasts[i]
            
            # Extract and validate temperature
            temp_celsius = day_data.get("temperature")
            temp_fahrenheit = None
            is_available = True
            
            if temp_celsius is None:
                is_available = False
                null_count += 1
                warning = f"temperature unavailable for {day_data.get('date', 'unknown')} (sensor malfunction)"
                if warning not in warnings:
                    warnings.append(warning)
            else:
                try:
                    temp_fahrenheit = (temp_celsius * 9/5) + 32
                except (TypeError, ValueError):
                    is_available = False
                    null_count += 1
            
            # Build day entry
            processed.append({
                "date": day_data.get("date", "unknown"),
                "temperature_c": temp_celsius if is_available else None,
                "temperature_f": round(temp_fahrenheit, 1) if temp_fahrenheit is not None else None,
                "condition": day_data.get("condition", "unknown"),
                "humidity": day_data.get("humidity", 0),
                "available": is_available,
            })
        
        # Check if insufficient data or has null values
        partial_data = False
        if len(forecasts) < days:
            partial_data = True
            warning = f"requested {days} days but only {available_days} available from external API"
            warnings.append(warning)
        
        # Check for null values - these also make data partial
        if null_count > 0:
            partial_data = True
        
        # Build data quality report
        data_quality = {
            "partial_data": partial_data,
            "days_available": available_days,
            "days_requested": days,
            "days_returned": len(processed),
            "null_values": null_count,
            "missing_fields": ["temperature"] if null_count > 0 else [],
            "warnings": warnings,
        }
        
        return processed, data_quality
    
    def _build_circuit_open_response(self, correlation_id: str) -> Dict[str, Any]:
        """Build response when circuit is open"""
        reset_wait = self.circuit_breaker.recovery_wait_seconds
        return {
            "status": "failed",
            "error_code": "CIRCUIT_BREAKER_OPEN",
            "message": f"Weather service temporarily unavailable. Please retry in {reset_wait} seconds.",
            "request_id": correlation_id,
            "metadata": {
                "timestamp": self._iso_timestamp(),
                "circuit_state": self.circuit_breaker.state.value,
                "reset_in_seconds": reset_wait,
                "failed_attempts": self.circuit_breaker.failure_count,
            }
        }
    
    def _build_cached_response(self, cached_response: Dict[str, Any]) -> Dict[str, Any]:
        """Build response from cache"""
        response = cached_response.copy()
        response["metadata"]["cache_hit"] = True
        return response
    
    @staticmethod
    def _iso_timestamp() -> str:
        """Get current timestamp in ISO format"""
        import datetime
        return datetime.datetime.now(datetime.timezone.utc).isoformat()

