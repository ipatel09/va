"""
HIK — Background network connectivity monitor.
Auto-detects online/offline status and switches modes seamlessly.
"""

import time
import threading
from enum import Enum
from typing import Optional, Callable

from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


class NetworkMode(Enum):
    """Network operating mode."""
    AUTO = "auto"
    ONLINE = "online"
    OFFLINE = "offline"


class NetworkMonitor:
    """
    Background network connectivity monitor.

    Features:
    - Periodic connectivity checks (configurable interval)
    - Auto-switch between online/offline modes
    - Force mode override (online/offline/auto)
    - Callback on mode change
    - Thread-safe status access
    """

    def __init__(self):
        self._check_interval = get_config("network.check_interval_sec", 30)
        self._check_endpoint = get_config("network.check_endpoint", "https://dns.google")
        self._timeout = get_config("network.timeout_sec", 3)
        self._auto_switch = get_config("network.auto_switch", True)

        # Parse force mode from config
        force_mode_str = get_config("network.force_mode", None)
        if force_mode_str == "online":
            self._mode = NetworkMode.ONLINE
        elif force_mode_str == "offline":
            self._mode = NetworkMode.OFFLINE
        else:
            self._mode = NetworkMode.AUTO

        self._is_online = True  # Assume online until first check
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._on_change: Optional[Callable[[bool], None]] = None

        logger.info(
            f"NetworkMonitor initialized — mode={self._mode.value}, "
            f"forced={self._mode != NetworkMode.AUTO}, "
            f"interval={self._check_interval}s"
        )

    @property
    def is_online(self) -> bool:
        """Check if currently online (thread-safe)."""
        with self._lock:
            if self._mode == NetworkMode.ONLINE:
                return True
            elif self._mode == NetworkMode.OFFLINE:
                return False
            return self._is_online

    @property
    def mode(self) -> NetworkMode:
        """Get current network mode."""
        return self._mode

    def set_mode(self, mode) -> None:
        """
        Set network mode (public API for settings panel).

        Args:
            mode: NetworkMode enum, or string ("auto", "online", "offline").
        """
        # Accept both string and enum
        if isinstance(mode, str):
            try:
                mode = NetworkMode(mode.lower())
            except ValueError:
                logger.warning(f"Invalid network mode: {mode}")
                return

        old_mode = self._mode
        self._mode = mode
        logger.info(f"Network mode changed: {old_mode.value} → {mode.value}")

        # Notify listeners
        if self._on_change:
            self._on_change(self.is_online)

    def get_mode(self) -> str:
        """Get current mode as string (for GUI)."""
        return self._mode.value

    def on_change(self, callback: Callable[[bool], None]) -> None:
        """Register a callback for when online/offline status changes."""
        self._on_change = callback

    def start(self) -> None:
        """Start the background connectivity monitor thread."""
        if self._running:
            return

        # Run first check synchronously so all components get correct state
        if self._mode == NetworkMode.AUTO:
            initial = self._check_connectivity()
            with self._lock:
                self._is_online = initial
            logger.info(f"Initial network status: {'online' if initial else 'offline'}")

        self._running = True
        self._thread = threading.Thread(
            target=self._monitor_loop,
            name="NetworkMonitor",
            daemon=True,
        )
        self._thread.start()
        logger.info("NetworkMonitor started")

    def stop(self) -> None:
        """Stop the background monitor."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("NetworkMonitor stopped")

    def check_now(self) -> bool:
        """
        Perform an immediate connectivity check.

        Returns:
            True if online.
        """
        return self._check_connectivity()

    def _monitor_loop(self) -> None:
        """Background loop that checks connectivity periodically."""
        while self._running:
            if self._mode == NetworkMode.AUTO:
                was_online = self._is_online
                is_online = self._check_connectivity()

                with self._lock:
                    self._is_online = is_online

                # Notify on change
                if was_online != is_online:
                    status = "online" if is_online else "offline"
                    logger.info(f"Network status changed: {status}")
                    if self._on_change:
                        try:
                            self._on_change(is_online)
                        except Exception as e:
                            logger.error(f"Network change callback failed: {e}")

            # Sleep in small intervals to allow quick shutdown
            for _ in range(self._check_interval * 2):
                if not self._running:
                    return
                time.sleep(0.5)

    def _check_connectivity(self) -> bool:
        """
        Check internet connectivity using multiple strategies.
        Ordered by speed and reliability:
        1. Raw socket to DNS (fastest, no SSL issues)
        2. httpx HEAD request (already installed, handles SSL properly)
        3. urllib fallback (may fail on macOS due to SSL cert issues)

        Returns:
            True if online.
        """
        # Strategy 1: Raw TCP socket to Google DNS (fastest, no SSL)
        try:
            import socket
            conn = socket.create_connection(("8.8.8.8", 53), timeout=self._timeout)
            conn.close()
            return True
        except (OSError, socket.timeout):
            pass

        # Strategy 2: httpx HEAD (handles macOS SSL correctly)
        try:
            import httpx
            r = httpx.head(self._check_endpoint, timeout=self._timeout, follow_redirects=True)
            return r.status_code < 500
        except Exception:
            pass

        # Strategy 3: urllib (may fail on macOS due to SSL cert issues)
        try:
            import urllib.request
            urllib.request.urlopen(self._check_endpoint, timeout=self._timeout)
            return True
        except Exception:
            pass

        return False
