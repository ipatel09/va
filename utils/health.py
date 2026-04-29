"""
HIK — System health monitor.
Tracks RAM usage, auto-unloads models when threshold exceeded, triggers GC.
"""

import gc
import time
import threading
from typing import Optional, Callable, List

from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


class HealthMonitor:
    """
    Background health monitor for system resources.

    Features:
    - Periodic RAM usage monitoring via psutil
    - Auto model unloading when threshold exceeded
    - Garbage collection trigger on high memory
    - Registered cleanup callbacks for model managers
    - Thread-safe status access
    """

    def __init__(self):
        self._max_ram_mb = get_config("performance.max_ram_mb", 3500)
        self._check_interval = get_config("performance.ram_check_interval_sec", 30)
        self._unload_threshold_mb = get_config(
            "performance.model_unload_threshold_mb", 3000
        )

        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._unload_callbacks: List[Callable[[], None]] = []
        self._current_ram_mb = 0.0
        self._lock = threading.Lock()

        logger.info(
            f"HealthMonitor initialized — max_ram={self._max_ram_mb}MB, "
            f"unload_threshold={self._unload_threshold_mb}MB, "
            f"interval={self._check_interval}s"
        )

    @property
    def current_ram_mb(self) -> float:
        """Current RAM usage in MB (thread-safe)."""
        with self._lock:
            return self._current_ram_mb

    @property
    def ram_percent(self) -> float:
        """Current RAM usage as percentage of max."""
        if self._max_ram_mb <= 0:
            return 0
        return (self.current_ram_mb / self._max_ram_mb) * 100

    @property
    def is_healthy(self) -> bool:
        """True if RAM usage is below the unload threshold."""
        return self.current_ram_mb < self._unload_threshold_mb

    def register_unload_callback(self, callback: Callable[[], None]) -> None:
        """
        Register a callback to be called when models should be unloaded.

        Typically called by STT/TTS managers to register their model unloading.

        Args:
            callback: Function to call when memory is high.
        """
        self._unload_callbacks.append(callback)
        logger.debug(f"Unload callback registered (total: {len(self._unload_callbacks)})")

    def start(self) -> None:
        """Start the background health monitor thread."""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(
            target=self._monitor_loop,
            name="HealthMonitor",
            daemon=True,
        )
        self._thread.start()
        logger.info("HealthMonitor started")

    def stop(self) -> None:
        """Stop the background monitor."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("HealthMonitor stopped")

    def check_now(self) -> dict:
        """
        Perform an immediate health check.

        Returns:
            Dict with ram_mb, ram_percent, is_healthy.
        """
        ram = self._get_ram_usage()
        with self._lock:
            self._current_ram_mb = ram

        return {
            "ram_mb": round(ram, 1),
            "ram_percent": round(self.ram_percent, 1),
            "max_ram_mb": self._max_ram_mb,
            "unload_threshold_mb": self._unload_threshold_mb,
            "is_healthy": self.is_healthy,
        }

    def _monitor_loop(self) -> None:
        """Background loop that checks system health periodically."""
        while self._running:
            ram = self._get_ram_usage()

            with self._lock:
                self._current_ram_mb = ram

            # Check if we need to unload models
            if ram > self._unload_threshold_mb:
                logger.warning(
                    f"RAM usage {ram:.0f}MB exceeds threshold "
                    f"{self._unload_threshold_mb}MB — triggering model unload"
                )
                self._trigger_unload()

            # Check if critically high
            if ram > self._max_ram_mb:
                logger.critical(
                    f"RAM usage {ram:.0f}MB exceeds max "
                    f"{self._max_ram_mb}MB — forcing GC"
                )
                gc.collect()

            # Sleep in small intervals for quick shutdown
            for _ in range(self._check_interval * 2):
                if not self._running:
                    return
                time.sleep(0.5)

    def _trigger_unload(self) -> None:
        """Call all registered unload callbacks."""
        for callback in self._unload_callbacks:
            try:
                callback()
            except Exception as e:
                logger.error(f"Unload callback failed: {e}")

        # Force garbage collection after unloading
        gc.collect()
        logger.info("Model unload + GC completed")

    @staticmethod
    def _get_ram_usage() -> float:
        """
        Get current process RAM usage in MB.

        Returns:
            RAM usage in megabytes.
        """
        try:
            import psutil
            process = psutil.Process()
            return process.memory_info().rss / (1024 * 1024)
        except ImportError:
            # psutil not installed — return 0 (skip monitoring)
            return 0.0
        except Exception:
            return 0.0
