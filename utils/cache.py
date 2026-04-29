"""
HIK — LRU response cache with SHA256 keys and persistent JSON storage.
Caches TTS audio and frequent query responses to disk.
"""

import json
import hashlib
import time
from pathlib import Path
from typing import Optional, Any
from collections import OrderedDict

from utils.logger import get_logger
from utils.helpers import get_config, get_project_root, ensure_dir

logger = get_logger(__name__)


class ResponseCache:
    """
    LRU cache with SHA256 hash keys and optional disk persistence.

    Features:
    - In-memory LRU with configurable max size
    - SHA256 hash keys for consistent, collision-resistant keying
    - Persistent JSON storage on disk (survives restarts)
    - Automatic eviction when max size exceeded
    - Hit/miss logging for performance monitoring
    """

    def __init__(
        self,
        max_size: Optional[int] = None,
        persist: bool = True,
        cache_dir: Optional[str] = None,
    ):
        self._max_size = max_size or get_config("memory.cache_max_size", 100)
        self._persist = persist
        self._cache: OrderedDict[str, dict] = OrderedDict()
        self._hits = 0
        self._misses = 0

        # Resolve cache directory
        if cache_dir:
            self._cache_dir = Path(cache_dir)
        else:
            self._cache_dir = get_project_root() / "cache"
        ensure_dir(self._cache_dir)

        self._index_file = self._cache_dir / "cache_index.json"

        # Load existing cache from disk
        if self._persist:
            self._load_index()

        logger.info(
            f"ResponseCache initialized — max_size={self._max_size}, "
            f"persist={self._persist}, entries={len(self._cache)}"
        )

    @staticmethod
    def hash_key(*args: str) -> str:
        """
        Generate a SHA256 hash key from one or more strings.

        Args:
            *args: Strings to hash together.

        Returns:
            Hex digest string.
        """
        combined = "|".join(str(a) for a in args)
        return hashlib.sha256(combined.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Optional[Any]:
        """
        Get a cached value by key.

        Args:
            key: Cache key (use hash_key() to generate).

        Returns:
            Cached value or None if not found/expired.
        """
        if key in self._cache:
            # Move to end (most recently used)
            self._cache.move_to_end(key)
            self._hits += 1
            logger.debug(f"Cache HIT: {key[:16]}...")
            return self._cache[key].get("value")

        self._misses += 1
        logger.debug(f"Cache MISS: {key[:16]}...")
        return None

    def set(self, key: str, value: Any) -> None:
        """
        Store a value in the cache.

        Args:
            key: Cache key.
            value: Value to cache.
        """
        if key in self._cache:
            self._cache.move_to_end(key)
            self._cache[key] = {"value": value, "timestamp": time.time()}
        else:
            # Evict oldest if at capacity
            while len(self._cache) >= self._max_size:
                evicted_key, _ = self._cache.popitem(last=False)
                logger.debug(f"Cache EVICT: {evicted_key[:16]}...")

            self._cache[key] = {"value": value, "timestamp": time.time()}

        if self._persist:
            self._save_index()

    def has(self, key: str) -> bool:
        """Check if a key exists in the cache."""
        return key in self._cache

    def delete(self, key: str) -> bool:
        """Delete a specific cache entry."""
        if key in self._cache:
            del self._cache[key]
            if self._persist:
                self._save_index()
            return True
        return False

    def clear(self) -> None:
        """Clear the entire cache."""
        self._cache.clear()
        self._hits = 0
        self._misses = 0
        if self._persist:
            self._save_index()
        logger.info("Cache cleared")

    @property
    def size(self) -> int:
        """Current number of cached entries."""
        return len(self._cache)

    @property
    def stats(self) -> dict:
        """Cache hit/miss statistics."""
        total = self._hits + self._misses
        hit_rate = (self._hits / total * 100) if total > 0 else 0
        return {
            "size": self.size,
            "max_size": self._max_size,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate_percent": round(hit_rate, 1),
        }

    # ─── Persistence ───

    def _load_index(self) -> None:
        """Load cache index from disk."""
        if not self._index_file.exists():
            return

        try:
            with open(self._index_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            if not isinstance(data, dict):
                logger.warning("Cache index file has invalid format, ignoring")
                return

            for key, entry in data.items():
                if isinstance(entry, dict) and "value" in entry:
                    self._cache[key] = entry

            logger.debug(f"Loaded {len(self._cache)} cache entries from disk")
        except (json.JSONDecodeError, IOError) as e:
            logger.warning(f"Failed to load cache index: {e}")

    def _save_index(self) -> None:
        """Save cache index to disk."""
        try:
            with open(self._index_file, "w", encoding="utf-8") as f:
                json.dump(dict(self._cache), f, indent=2, default=str)
        except IOError as e:
            logger.warning(f"Failed to save cache index: {e}")
