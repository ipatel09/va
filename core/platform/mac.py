"""
HIK — macOS platform APIs.
System controls via AppleScript, subprocess, and native macOS commands.

Includes fuzzy app name resolution for common short names.
"""

import subprocess
import shlex
from typing import Optional

from utils.logger import get_logger

logger = get_logger(__name__)

# ─── Common app name aliases ───
# Maps colloquial/short names to actual macOS app bundle names.
_APP_ALIASES = {
    "chrome": "Google Chrome",
    "firefox": "Firefox",
    "safari": "Safari",
    "vscode": "Visual Studio Code",
    "code": "Visual Studio Code",
    "terminal": "Terminal",
    "iterm": "iTerm",
    "slack": "Slack",
    "discord": "Discord",
    "spotify": "Spotify",
    "music": "Music",
    "mail": "Mail",
    "notes": "Notes",
    "photos": "Photos",
    "messages": "Messages",
    "facetime": "FaceTime",
    "calendar": "Calendar",
    "reminders": "Reminders",
    "maps": "Maps",
    "calculator": "Calculator",
    "preview": "Preview",
    "finder": "Finder",
    "settings": "System Settings",
    "system preferences": "System Settings",
    "activity monitor": "Activity Monitor",
    "xcode": "Xcode",
    "word": "Microsoft Word",
    "excel": "Microsoft Excel",
    "powerpoint": "Microsoft PowerPoint",
    "teams": "Microsoft Teams",
    "zoom": "zoom.us",
    "whatsapp": "WhatsApp",
    "telegram": "Telegram",
    "notion": "Notion",
    "obsidian": "Obsidian",
    "vlc": "VLC",
    "brave": "Brave Browser",
    "edge": "Microsoft Edge",
    "arc": "Arc",
}


def _resolve_app_name(name: str) -> str:
    """
    Resolve common short names to actual macOS app bundle names.

    Examples:
        "chrome"  → "Google Chrome"
        "vscode"  → "Visual Studio Code"
        "Safari"  → "Safari" (already correct)
    """
    return _APP_ALIASES.get(name.lower().strip(), name.strip())


def open_app(name: str) -> str:
    """Open an application by name (with alias resolution)."""
    resolved = _resolve_app_name(name)
    try:
        proc = subprocess.Popen(
            ["open", "-a", resolved],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass  # App launched successfully, still running — expected

        # Check if open command failed (non-zero exit code)
        if proc.returncode and proc.returncode != 0:
            stderr = proc.stderr.read().decode() if proc.stderr else ""
            logger.warning(f"open -a '{resolved}' failed (rc={proc.returncode}): {stderr[:100]}")
            # If resolved name failed and it was different from original, try original
            if resolved.lower() != name.lower().strip():
                logger.info(f"Retrying with original name: '{name}'")
                subprocess.Popen(
                    ["open", "-a", name.strip()],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            return f"Opening {resolved}."

        logger.info(f"Opened app: {resolved}")
        return f"Opening {resolved}."
    except Exception as e:
        logger.error(f"Failed to open {resolved}: {e}")
        return f"I couldn't open {name}."


def close_app(name: str) -> str:
    """Close an application by name using AppleScript (with alias resolution)."""
    resolved = _resolve_app_name(name)
    try:
        # First check if the app is actually running
        check = subprocess.run(
            ["osascript", "-e",
             f'tell application "System Events" to (name of processes) contains "{resolved}"'],
            capture_output=True, text=True, timeout=5,
        )
        if check.stdout.strip().lower() != "true":
            return f"{resolved} doesn't seem to be running."

        script = f'tell application "{resolved}" to quit'
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
        logger.info(f"Closed app: {resolved}")
        return f"Closing {resolved}."
    except subprocess.TimeoutExpired:
        logger.warning(f"close_app timed out for '{resolved}' — force killing")
        try:
            subprocess.run(["pkill", "-x", resolved], capture_output=True, timeout=3)
            return f"Force-closed {resolved}."
        except Exception:
            return f"I couldn't close {resolved}. It may be unresponsive."
    except Exception as e:
        logger.error(f"Failed to close {resolved}: {e}")
        return f"I couldn't close {name}."


def set_volume(level: int) -> str:
    """Set system volume (0-100)."""
    try:
        # macOS volume is 0-100
        vol = max(0, min(100, level))
        script = f"set volume output volume {vol}"
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
        logger.info(f"Volume set to {vol}")
        return f"Volume set to {vol} percent."
    except Exception as e:
        logger.error(f"Failed to set volume: {e}")
        return "I couldn't change the volume."


def get_volume() -> int:
    """Get current system volume (0-100). Returns -1 on failure."""
    try:
        result = subprocess.run(
            ["osascript", "-e", "output volume of (get volume settings)"],
            capture_output=True, text=True, timeout=5,
        )
        return int(result.stdout.strip())
    except Exception as e:
        logger.warning(f"get_volume failed: {e}")
        return -1


def mute() -> str:
    """Mute system audio."""
    try:
        subprocess.run(["osascript", "-e", "set volume with output muted"], capture_output=True, timeout=5)
        return "System muted."
    except Exception:
        return "I couldn't mute the system."


def unmute() -> str:
    """Unmute system audio."""
    try:
        subprocess.run(["osascript", "-e", "set volume without output muted"], capture_output=True, timeout=5)
        return "System unmuted."
    except Exception:
        return "I couldn't unmute the system."


def volume_up() -> str:
    """Increase volume by 10%."""
    current = get_volume()
    if current >= 0:
        return set_volume(min(100, current + 10))
    # Can't read current volume — inform user and set a reasonable level
    logger.warning("volume_up: couldn't read current volume, setting to 60%")
    return set_volume(60)


def volume_down() -> str:
    """Decrease volume by 10%."""
    current = get_volume()
    if current >= 0:
        return set_volume(max(0, current - 10))
    # Can't read current volume — inform user and set a reasonable level
    logger.warning("volume_down: couldn't read current volume, setting to 40%")
    return set_volume(40)


def set_brightness(level: int) -> str:
    """Set display brightness (0-100)."""
    try:
        # Use brightness CLI if available
        brightness = max(0.0, min(1.0, level / 100.0))
        subprocess.run(
            ["brightness", str(brightness)],
            capture_output=True, timeout=5,
        )
        logger.info(f"Brightness set to {level}%")
        return f"Brightness set to {level} percent."
    except FileNotFoundError:
        # Fallback via AppleScript (limited)
        try:
            script = f'tell application "System Events" to key code 145'  # brightness up
            subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
            return f"Adjusted brightness."
        except Exception:
            return "I couldn't change the brightness. Install 'brightness' CLI with: brew install brightness"
    except Exception as e:
        logger.error(f"Failed to set brightness: {e}")
        return "I couldn't change the brightness."


def brightness_up() -> str:
    """Increase brightness."""
    return set_brightness(80)


def brightness_down() -> str:
    """Decrease brightness."""
    return set_brightness(40)


def take_screenshot() -> str:
    """Take a screenshot and save to Desktop."""
    try:
        import datetime
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"~/Desktop/screenshot_{timestamp}.png"
        subprocess.run(
            ["screencapture", "-x", subprocess.os.path.expanduser(path)],
            capture_output=True, timeout=10,
        )
        logger.info(f"Screenshot saved to {path}")
        return f"Screenshot saved to your Desktop."
    except Exception as e:
        logger.error(f"Screenshot failed: {e}")
        return "I couldn't take a screenshot."


def get_battery() -> str:
    """Get battery level and charging status."""
    try:
        result = subprocess.run(
            ["pmset", "-g", "batt"],
            capture_output=True, text=True, timeout=5,
        )
        output = result.stdout
        # Parse: "... 85%; charging; ..."
        import re
        match = re.search(r"(\d+)%", output)
        if match:
            level = match.group(1)
            charging = "charging" in output.lower()
            status = "charging" if charging else "on battery"
            return f"Battery is at {level} percent, {status}."
        return "I couldn't read the battery level."
    except Exception as e:
        logger.error(f"Battery check failed: {e}")
        return "I couldn't check the battery."


def lock_screen() -> str:
    """Lock the screen."""
    try:
        subprocess.Popen(
            ["/System/Library/CoreServices/Menu Extras/User.menu/Contents/Resources/CGSession", "-suspend"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return "Locking the screen."
    except Exception:
        return "I couldn't lock the screen."


def sleep_computer() -> str:
    """Put the computer to sleep."""
    try:
        subprocess.run(["pmset", "sleepnow"], capture_output=True, timeout=5)
        return "Putting the computer to sleep."
    except Exception:
        return "I couldn't put the computer to sleep."


def shutdown_computer() -> str:
    """Shut down the computer."""
    try:
        subprocess.run(
            ["osascript", "-e", 'tell application "System Events" to shut down'],
            capture_output=True, timeout=5,
        )
        return "Shutting down."
    except Exception:
        return "I couldn't shut down the computer."


def restart_computer() -> str:
    """Restart the computer."""
    try:
        subprocess.run(
            ["osascript", "-e", 'tell application "System Events" to restart'],
            capture_output=True, timeout=5,
        )
        return "Restarting."
    except Exception:
        return "I couldn't restart the computer."


def system_tts(text: str) -> bool:
    """Speak text using macOS `say` command."""
    try:
        subprocess.run(["say", text], capture_output=True, timeout=60)
        return True
    except Exception:
        return False


def send_notification(title: str, message: str) -> str:
    """Send a macOS notification."""
    try:
        script = f'display notification "{message}" with title "{title}"'
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
        return f"Notification sent: {title}"
    except Exception:
        return "I couldn't send the notification."
