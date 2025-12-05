"""
Circuit Breaker Pattern Implementation
Protects against cascading failures with CLOSED → OPEN → HALF_OPEN states
"""
from enum import Enum
from datetime import datetime, timedelta, timezone
from typing import Optional
import threading


class CircuitState(Enum):
    """Circuit breaker states"""
    CLOSED = "CLOSED"           # Normal operation
    OPEN = "OPEN"               # Fail-fast (no external calls)
    HALF_OPEN = "HALF_OPEN"     # Testing recovery


class CircuitBreaker:
    """
    Circuit breaker to prevent cascading failures.
    
    State transitions:
    - CLOSED → OPEN: After N consecutive failures
    - OPEN → HALF_OPEN: After timeout
    - HALF_OPEN → CLOSED: If probe request succeeds
    - HALF_OPEN → OPEN: If probe request fails
    """
    
    def __init__(self, 
                 failure_threshold: int = 5,
                 recovery_timeout_s: int = 30,
                 expected_exception = Exception):
        """
        Initialize circuit breaker
        
        Args:
            failure_threshold: Consecutive failures before opening
            recovery_timeout_s: Seconds before attempting recovery
            expected_exception: Exception type to catch
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout_s = recovery_timeout_s
        self.expected_exception = expected_exception
        
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time: Optional[datetime] = None
        self._success_count_in_half_open = 0
        self._lock = threading.Lock()
        
        # Audit trail
        self._state_transitions: list = []
    
    @property
    def state(self) -> CircuitState:
        """Get current circuit state"""
        with self._lock:
            if self._state == CircuitState.OPEN:
                # Check if timeout has elapsed
                if self._last_failure_time:
                    elapsed = datetime.now(timezone.utc) - self._last_failure_time
                    if elapsed >= timedelta(seconds=self.recovery_timeout_s):
                        self._transition_to(CircuitState.HALF_OPEN, "Recovery timeout elapsed")
            return self._state
    
    @property
    def is_closed(self) -> bool:
        """True if circuit is closed (normal operation)"""
        return self.state == CircuitState.CLOSED
    
    @property
    def is_open(self) -> bool:
        """True if circuit is open (fail-fast)"""
        return self.state == CircuitState.OPEN
    
    @property
    def is_half_open(self) -> bool:
        """True if circuit is half-open (testing recovery)"""
        return self.state == CircuitState.HALF_OPEN
    
    @property
    def failure_count(self) -> int:
        """Get current failure count"""
        with self._lock:
            return self._failure_count
    
    @property
    def recovery_wait_seconds(self) -> int:
        """Seconds until circuit attempts recovery"""
        if not self.is_open or not self._last_failure_time:
            return 0
        
        elapsed = datetime.now(timezone.utc) - self._last_failure_time
        remaining = self.recovery_timeout_s - elapsed.total_seconds()
        return max(0, int(remaining))
    
    def record_success(self):
        """Record successful external call"""
        with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                # Successful recovery
                self._transition_to(CircuitState.CLOSED, "Probe request succeeded")
                self._failure_count = 0
                self._success_count_in_half_open = 0
            elif self._state == CircuitState.CLOSED:
                # Normal success
                self._failure_count = 0
    
    def record_failure(self):
        """Record external call failure"""
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = datetime.now(timezone.utc)
            
            if self._state == CircuitState.HALF_OPEN:
                # Recovery failed
                self._transition_to(CircuitState.OPEN, "Probe request failed")
            elif self._state == CircuitState.CLOSED:
                if self._failure_count >= self.failure_threshold:
                    # Threshold reached
                    self._transition_to(CircuitState.OPEN, 
                                      f"{self.failure_threshold} consecutive failures")
    
    def call(self, func, *args, **kwargs):
        """
        Execute function with circuit breaker protection
        
        Args:
            func: Callable to execute
            *args, **kwargs: Function arguments
            
        Returns:
            Function return value
            
        Raises:
            Exception: If circuit is open
            Original exception: If function fails and circuit is closed/half-open
        """
        if self.state == CircuitState.OPEN:
            raise CircuitBreakerOpenException(
                f"Circuit breaker is OPEN. "
                f"Retry in {self.recovery_wait_seconds} seconds."
            )
        
        try:
            result = func(*args, **kwargs)
            self.record_success()
            return result
        except self.expected_exception as e:
            self.record_failure()
            raise
    
    def _transition_to(self, new_state: CircuitState, reason: str):
        """Transition to new state (must be called with lock held)"""
        old_state = self._state
        self._state = new_state
        
        # Record transition
        transition = {
            "from": old_state.value,
            "to": new_state.value,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "reason": reason,
            "failure_count": self._failure_count,
        }
        self._state_transitions.append(transition)
    
    def reset(self):
        """Manually reset circuit to CLOSED state"""
        with self._lock:
            self._transition_to(CircuitState.CLOSED, "Manual reset")
            self._failure_count = 0
            self._last_failure_time = None
            self._success_count_in_half_open = 0
    
    @property
    def state_transitions(self) -> list:
        """Get audit trail of state transitions"""
        with self._lock:
            return self._state_transitions.copy()


class CircuitBreakerOpenException(Exception):
    """Exception raised when circuit breaker is open"""
    pass

