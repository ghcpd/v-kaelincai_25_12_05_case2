"""
Retry Handler with Exponential Backoff and Jitter
Implements resilient retry logic for transient failures
"""
import time
import random
from typing import Callable, Any, Tuple, Optional, Type
from enum import Enum


class RetryStrategy(Enum):
    """Retry strategies"""
    EXPONENTIAL = "exponential"
    LINEAR = "linear"
    FIXED = "fixed"


class RetryConfig:
    """Configuration for retry behavior"""
    
    def __init__(self,
                 max_attempts: int = 5,
                 base_delay_ms: int = 100,
                 max_delay_ms: int = 5000,
                 backoff_multiplier: float = 2.0,
                 jitter_factor: float = 0.2,
                 timeout_per_attempt_s: float = 3.0,
                 total_timeout_s: float = 10.0,
                 strategy: RetryStrategy = RetryStrategy.EXPONENTIAL,
                 retryable_exceptions: Tuple[Type[Exception], ...] = (Exception,)):
        """
        Initialize retry configuration
        
        Args:
            max_attempts: Maximum number of attempts
            base_delay_ms: Base delay in milliseconds (for exponential backoff)
            max_delay_ms: Maximum delay in milliseconds
            backoff_multiplier: Multiplier for exponential backoff (e.g., 2.0 = double each time)
            jitter_factor: Jitter as factor of delay (e.g., 0.2 = ±20%)
            timeout_per_attempt_s: Timeout per attempt in seconds
            total_timeout_s: Total timeout for all retries in seconds
            strategy: Retry strategy (exponential, linear, fixed)
            retryable_exceptions: Tuple of exception types to retry on
        """
        self.max_attempts = max_attempts
        self.base_delay_ms = base_delay_ms
        self.max_delay_ms = max_delay_ms
        self.backoff_multiplier = backoff_multiplier
        self.jitter_factor = jitter_factor
        self.timeout_per_attempt_s = timeout_per_attempt_s
        self.total_timeout_s = total_timeout_s
        self.strategy = strategy
        self.retryable_exceptions = retryable_exceptions


class RetryResult:
    """Result of retry operation"""
    
    def __init__(self):
        self.attempt_count = 0
        self.last_exception: Optional[Exception] = None
        self.last_result: Optional[Any] = None
        self.total_elapsed_ms: float = 0.0
        self.delays_ms: list = []
        self.success = False


class RetryHandler:
    """Handles retry logic with exponential backoff and jitter"""
    
    def __init__(self, config: RetryConfig):
        self.config = config
    
    def execute(self, func: Callable, *args, **kwargs):
        """
        Execute function with retry logic
        
        Args:
            func: Callable to execute
            *args, **kwargs: Function arguments
            
        Returns:
            Tuple of (result, RetryResult)
            
        Raises:
            Final exception if all retries exhausted
        """
        result_info = RetryResult()
        start_time = time.time()
        
        for attempt in range(self.config.max_attempts):
            result_info.attempt_count = attempt + 1
            
            try:
                # Execute function
                result = func(*args, **kwargs)
                result_info.last_result = result
                result_info.success = True
                result_info.total_elapsed_ms = (time.time() - start_time) * 1000
                return result, result_info
            
            except self.config.retryable_exceptions as e:
                result_info.last_exception = e
                elapsed = (time.time() - start_time) * 1000
                result_info.total_elapsed_ms = elapsed
                
                # Check if we should retry
                if attempt < self.config.max_attempts - 1:
                    # Calculate delay for next attempt
                    delay_ms = self._calculate_delay(attempt)
                    
                    # Check total timeout
                    if elapsed + delay_ms > self.config.total_timeout_s * 1000:
                        # Total timeout exceeded, don't retry
                        raise
                    
                    result_info.delays_ms.append(delay_ms)
                    time.sleep(delay_ms / 1000.0)
                else:
                    # All retries exhausted
                    raise
    
    def _calculate_delay(self, attempt: int) -> float:
        """
        Calculate delay for retry attempt
        
        Args:
            attempt: Attempt number (0-indexed)
            
        Returns:
            Delay in milliseconds
        """
        if self.config.strategy == RetryStrategy.EXPONENTIAL:
            # Exponential: base * multiplier^attempt
            delay = self.config.base_delay_ms * (self.config.backoff_multiplier ** attempt)
        elif self.config.strategy == RetryStrategy.LINEAR:
            # Linear: base * (attempt + 1)
            delay = self.config.base_delay_ms * (attempt + 1)
        else:  # FIXED
            # Fixed: base
            delay = self.config.base_delay_ms
        
        # Apply max delay cap
        delay = min(delay, self.config.max_delay_ms)
        
        # Apply jitter: add random ±factor to delay
        jitter_amount = delay * self.config.jitter_factor
        jitter = random.uniform(-jitter_amount, jitter_amount)
        delay = max(0, delay + jitter)
        
        return delay


class RetryableHTTPException(Exception):
    """Exception for retryable HTTP errors"""
    
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        super().__init__(f"HTTP {status_code}: {message}")


class TransientHTTPError:
    """Determine if HTTP error is transient (retryable)"""
    
    # Transient HTTP status codes
    RETRYABLE_STATUSES = {
        408,  # Request Timeout
        429,  # Too Many Requests
        500,  # Internal Server Error
        502,  # Bad Gateway
        503,  # Service Unavailable
        504,  # Gateway Timeout
    }
    
    @classmethod
    def is_retryable(cls, status_code: int) -> bool:
        """Check if HTTP status is transient/retryable"""
        return status_code in cls.RETRYABLE_STATUSES

