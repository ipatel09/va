"""
HIK — Platform abstraction layer.
Auto-detects OS and exports the correct platform module.
Both mac.py and windows.py expose an identical API.
"""

import sys

from utils.logger import get_logger

logger = get_logger(__name__)

if sys.platform == "darwin":
    from core.platform.mac import *
    _platform_name = "macOS"
elif sys.platform == "win32":
    from core.platform.windows import *
    _platform_name = "Windows"
else:
    _platform_name = "Unknown"
    logger.warning(f"Unsupported platform: {sys.platform}")

    # Stub functions for unsupported platforms
    def open_app(name): return f"Platform {sys.platform} not supported."
    def close_app(name): return f"Platform {sys.platform} not supported."
    def set_volume(level): return "Not supported."
    def get_volume(): return -1
    def mute(): return "Not supported."
    def unmute(): return "Not supported."
    def volume_up(): return "Not supported."
    def volume_down(): return "Not supported."
    def set_brightness(level): return "Not supported."
    def brightness_up(): return "Not supported."
    def brightness_down(): return "Not supported."
    def take_screenshot(): return "Not supported."
    def get_battery(): return "Not supported."
    def lock_screen(): return "Not supported."
    def sleep_computer(): return "Not supported."
    def shutdown_computer(): return "Not supported."
    def restart_computer(): return "Not supported."
    def system_tts(text): return False
    def send_notification(title, message): return "Not supported."

logger.info(f"Platform: {_platform_name}")
