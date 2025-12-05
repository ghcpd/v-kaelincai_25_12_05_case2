"""
Idempotency Cache Module
Implements request deduplication using idempotency keys
"""
from typing import Optional, Dict, Any
from datetime import datetime, timedelta, timezone
import threading


class CacheEntry:
    """Single cache entry with TTL"""
    
    def __init__(self, value: Any, ttl_seconds: int = 600):
        self.value = value
        self.created_at = datetime.now(timezone.utc)
        self.ttl_seconds = ttl_seconds
    
    def is_expired(self) -> bool:
        """Check if entry has expired"""
        age = datetime.now(timezone.utc) - self.created_at
        return age > timedelta(seconds=self.ttl_seconds)


class IdempotencyCache:
    """
    In-memory cache for request idempotency
    
    Prevents duplicate processing of retried requests
    TTL-based eviction; automatic cleanup of expired entries
    """
    
    def __init__(self, default_ttl_seconds: int = 600, max_entries: int = 10000):
        """
        Initialize idempotency cache
        
        Args:
            default_ttl_seconds: Default time-to-live for entries (10 minutes)
            max_entries: Maximum entries before cleanup
        """
        self.default_ttl_seconds = default_ttl_seconds
        self.max_entries = max_entries
        self._cache: Dict[str, CacheEntry] = {}
        self._lock = threading.Lock()
        self._stats = {
            "hits": 0,
            "misses": 0,
            "puts": 0,
            "evictions": 0,
        }
    
    def get(self, idempotency_key: str) -> Optional[Any]:
        """
        Get cached value by idempotency key
        
        Args:
            idempotency_key: Unique request identifier
            
        Returns:
            Cached value if found and not expired, None otherwise
        """
        with self._lock:
            if idempotency_key not in self._cache:
                self._stats["misses"] += 1
                return None
            
            entry = self._cache[idempotency_key]
            
            if entry.is_expired():
                # Entry expired, remove and return None
                del self._cache[idempotency_key]
                self._stats["misses"] += 1
                self._stats["evictions"] += 1
                return None
            
            # Cache hit
            self._stats["hits"] += 1
            return entry.value
    
    def put(self, idempotency_key: str, value: Any, ttl_seconds: Optional[int] = None):
        """
        Store value in cache with idempotency key
        
        Args:
            idempotency_key: Unique request identifier
            value: Value to cache
            ttl_seconds: Time-to-live in seconds (uses default if not specified)
        """
        with self._lock:
            ttl = ttl_seconds or self.default_ttl_seconds
            self._cache[idempotency_key] = CacheEntry(value, ttl)
            self._stats["puts"] += 1
            
            # Cleanup if cache is too large
            if len(self._cache) > self.max_entries:
                self._cleanup_expired()
    
    def clear(self):
        """Clear all cache entries"""
        with self._lock:
            self._cache.clear()
    
    def _cleanup_expired(self):
        """Remove expired entries (must be called with lock held)"""
        expired_keys = [
            key for key, entry in self._cache.items()
            if entry.is_expired()
        ]
        for key in expired_keys:
            del self._cache[key]
            self._stats["evictions"] += 1
        
        # If still over limit, remove oldest entries
        if len(self._cache) > self.max_entries:
            sorted_entries = sorted(
                self._cache.items(),
                key=lambda item: item[1].created_at
            )
            remove_count = len(self._cache) - self.max_entries
            for key, _ in sorted_entries[:remove_count]:
                del self._cache[key]
                self._stats["evictions"] += 1
    
    @property
    def size(self) -> int:
        """Get current cache size"""
        with self._lock:
            return len(self._cache)
    
    @property
    def stats(self) -> Dict[str, Any]:
        """Get cache statistics"""
        with self._lock:
            total_requests = self._stats["hits"] + self._stats["misses"]
            hit_rate = (
                self._stats["hits"] / total_requests * 100
                if total_requests > 0
                else 0
            )
            return {
                "hits": self._stats["hits"],
                "misses": self._stats["misses"],
                "hit_rate_percent": round(hit_rate, 2),
                "puts": self._stats["puts"],
                "evictions": self._stats["evictions"],
                "current_size": len(self._cache),
                "max_size": self.max_entries,
            }

