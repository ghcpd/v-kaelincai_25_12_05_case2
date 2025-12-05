"""
Structured Logging Module for Weather Service v2
Provides JSON-formatted logging with correlation IDs and sensitive field masking
"""
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional
import uuid


class CorrelationIDFilter(logging.Filter):
    """Add correlation_id to all log records"""
    
    _correlation_id: Optional[str] = None
    
    @classmethod
    def set_correlation_id(cls, correlation_id: str):
        """Set the current correlation ID"""
        cls._correlation_id = correlation_id
    
    def filter(self, record):
        record.correlation_id = self._correlation_id or str(uuid.uuid4())
        return True


class StructuredLogger:
    """JSON structured logging with masking and correlation"""
    
    def __init__(self, service_name: str = "weather_api_v2"):
        self.service_name = service_name
        self.logger = logging.getLogger(service_name)
        
        # Setup JSON formatter
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            handler.addFilter(CorrelationIDFilter())
            formatter = logging.Formatter(
                fmt='%(message)s',
                datefmt='%Y-%m-%dT%H:%M:%S'
            )
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)
    
    def _mask_sensitive_fields(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Mask sensitive fields like API keys"""
        sensitive_keys = ['api_key', 'token', 'password', 'authorization']
        masked = {}
        for key, value in data.items():
            if any(sensitive in key.lower() for sensitive in sensitive_keys):
                masked[key] = '***MASKED***'
            elif isinstance(value, dict):
                masked[key] = self._mask_sensitive_fields(value)
            else:
                masked[key] = value
        return masked
    
    def _build_base_entry(self) -> Dict[str, Any]:
        """Build base log entry with timestamp and service"""
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "service": self.service_name,
        }
    
    def log_request_start(self, correlation_id: str, city: str, days: int, method: str, path: str):
        """Log request start"""
        CorrelationIDFilter.set_correlation_id(correlation_id)
        entry = self._build_base_entry()
        entry.update({
            "correlation_id": correlation_id,
            "level": "INFO",
            "event": "request_start",
            "method": method,
            "path": path,
            "city": city,
            "days_requested": days,
        })
        self.logger.info(json.dumps(entry))
    
    def log_cache_lookup(self, correlation_id: str, cache_key: str, cache_hit: bool):
        """Log idempotency cache lookup"""
        entry = self._build_base_entry()
        entry.update({
            "correlation_id": correlation_id,
            "level": "DEBUG",
            "event": "cache_lookup",
            "cache_key": cache_key,
            "cache_hit": cache_hit,
        })
        self.logger.info(json.dumps(entry))
    
    def log_external_api_attempt(self, correlation_id: str, attempt: int, max_attempts: int):
        """Log external API call attempt"""
        entry = self._build_base_entry()
        entry.update({
            "correlation_id": correlation_id,
            "level": "DEBUG",
            "event": "external_api_attempt",
            "attempt_number": attempt + 1,
            "max_attempts": max_attempts,
        })
        self.logger.info(json.dumps(entry))
    
    def log_external_api_result(self, correlation_id: str, attempt: int, status_code: int, 
                               latency_ms: float, error: Optional[str] = None):
        """Log external API call result"""
        entry = self._build_base_entry()
        entry.update({
            "correlation_id": correlation_id,
            "level": "DEBUG" if status_code == 200 else "WARN",
            "event": "external_api_result",
            "attempt_number": attempt + 1,
            "status_code": status_code,
            "latency_ms": round(latency_ms, 2),
            "error": error,
        })
        self.logger.info(json.dumps(entry))
    
    def log_retry_delay(self, correlation_id: str, delay_ms: int, attempt: int):
        """Log retry backoff delay"""
        entry = self._build_base_entry()
        entry.update({
            "correlation_id": correlation_id,
            "level": "DEBUG",
            "event": "retry_delay",
            "delay_ms": delay_ms,
            "attempt_number": attempt + 1,
        })
        self.logger.info(json.dumps(entry))
    
    def log_circuit_breaker_state_change(self, correlation_id: str, old_state: str, new_state: str, reason: str):
        """Log circuit breaker state transition"""
        entry = self._build_base_entry()
        entry.update({
            "correlation_id": correlation_id,
            "level": "WARN",
            "event": "circuit_breaker_state_change",
            "old_state": old_state,
            "new_state": new_state,
            "reason": reason,
        })
        self.logger.info(json.dumps(entry))
    
    def log_request_complete(self, correlation_id: str, city: str, days: int, status_code: int,
                            retry_attempts: int, total_latency_ms: float, 
                            partial_data: bool, warnings: list, data_quality: Dict[str, Any]):
        """Log request completion"""
        entry = self._build_base_entry()
        entry.update({
            "correlation_id": correlation_id,
            "level": "INFO",
            "event": "request_complete",
            "city": city,
            "days_requested": days,
            "status_code": status_code,
            "retry_attempts": retry_attempts,
            "total_latency_ms": round(total_latency_ms, 2),
            "partial_data": partial_data,
            "data_quality": data_quality,
            "warnings_count": len(warnings),
        })
        self.logger.info(json.dumps(entry))
    
    def log_error(self, correlation_id: str, event: str, error_msg: str, error_type: str, 
                  context: Optional[Dict[str, Any]] = None):
        """Log error with context"""
        entry = self._build_base_entry()
        entry.update({
            "correlation_id": correlation_id,
            "level": "ERROR",
            "event": event,
            "error_type": error_type,
            "error_message": error_msg,
            "context": context or {},
        })
        self.logger.info(json.dumps(entry))

