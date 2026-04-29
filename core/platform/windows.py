"""
HIK — Windows platform APIs.
System controls via PowerShell, pycaw, WMI, and ctypes.
"""

import subprocess
from typing import Optional

from utils.logger import get_logger

logger = get_logger(__name__)


def open_app(name: str) -> str:
    """Open an application by name."""
    try:
        subprocess.Popen(["powershell", "-Command", f"Start-Process '{name}'"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        logger.info(f"Opened app: {name}")
        return f"Opening {name}."
    except Exception as e:
        logger.error(f"Failed to open {name}: {e}")
        return f"I couldn't open {name}."


def close_app(name: str) -> str:
    """Close an application by name."""
    try:
        subprocess.run(
            ["powershell", "-Command", f"Stop-Process -Name '{name}' -Force -ErrorAction SilentlyContinue"],
            capture_output=True, timeout=5,
        )
        logger.info(f"Closed app: {name}")
        return f"Closing {name}."
    except Exception as e:
        logger.error(f"Failed to close {name}: {e}")
        return f"I couldn't close {name}."


def set_volume(level: int) -> str:
    """Set system volume (0-100)."""
    try:
        vol = max(0, min(100, level))
        # Use nircmd if available, otherwise PowerShell
        ps_cmd = (
            f"$wshShell = New-Object -ComObject WScript.Shell; "
            f"1..50 | ForEach-Object {{ $wshShell.SendKeys([char]174) }}; "
            f"1..{vol // 2} | ForEach-Object {{ $wshShell.SendKeys([char]175) }}"
        )
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, timeout=10)
        logger.info(f"Volume set to {vol}")
        return f"Volume set to {vol} percent."
    except Exception as e:
        logger.error(f"Failed to set volume: {e}")
        return "I couldn't change the volume."


def get_volume() -> int:
    """Get current system volume (approximate)."""
    try:
        # Use pycaw if available
        from ctypes import cast, POINTER
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = cast(interface, POINTER(IAudioEndpointVolume))
        level = volume.GetMasterVolumeLevelScalar()
        return int(level * 100)
    except ImportError:
        return -1
    except Exception:
        return -1


def mute() -> str:
    """Mute system audio."""
    try:
        ps_cmd = '(New-Object -ComObject WScript.Shell).SendKeys([char]173)'
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, timeout=5)
        return "System muted."
    except Exception:
        return "I couldn't mute the system."


def unmute() -> str:
    """Unmute system audio."""
    return mute()  # Same key toggles mute/unmute


def volume_up() -> str:
    """Increase volume."""
    try:
        ps_cmd = '1..5 | ForEach-Object { (New-Object -ComObject WScript.Shell).SendKeys([char]175) }'
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, timeout=5)
        return "Volume increased."
    except Exception:
        return "I couldn't increase the volume."


def volume_down() -> str:
    """Decrease volume."""
    try:
        ps_cmd = '1..5 | ForEach-Object { (New-Object -ComObject WScript.Shell).SendKeys([char]174) }'
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, timeout=5)
        return "Volume decreased."
    except Exception:
        return "I couldn't decrease the volume."


def set_brightness(level: int) -> str:
    """Set display brightness (0-100)."""
    try:
        brightness = max(0, min(100, level))
        ps_cmd = (
            f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
            f".WmiSetBrightness(1, {brightness})"
        )
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, timeout=5)
        logger.info(f"Brightness set to {brightness}%")
        return f"Brightness set to {brightness} percent."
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
        path = f"%USERPROFILE%\\Desktop\\screenshot_{timestamp}.png"
        ps_cmd = (
            f"Add-Type -AssemblyName System.Windows.Forms; "
            f"$screen = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
            f"$bitmap = New-Object System.Drawing.Bitmap($screen.Width, $screen.Height); "
            f"$graphics = [System.Drawing.Graphics]::FromImage($bitmap); "
            f"$graphics.CopyFromScreen($screen.Location, [System.Drawing.Point]::Empty, $screen.Size); "
            f"$bitmap.Save('{path}');"
        )
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, timeout=10)
        return "Screenshot saved to your Desktop."
    except Exception as e:
        logger.error(f"Screenshot failed: {e}")
        return "I couldn't take a screenshot."


def get_battery() -> str:
    """Get battery level and charging status."""
    try:
        ps_cmd = (
            "(Get-WmiObject Win32_Battery | "
            "Select-Object EstimatedChargeRemaining, BatteryStatus | "
            "ConvertTo-Json)"
        )
        result = subprocess.run(
            ["powershell", "-Command", ps_cmd],
            capture_output=True, text=True, timeout=5,
        )
        import json
        data = json.loads(result.stdout)
        level = data.get("EstimatedChargeRemaining", "unknown")
        status_code = data.get("BatteryStatus", 0)
        status = "charging" if status_code == 2 else "on battery"
        return f"Battery is at {level} percent, {status}."
    except Exception as e:
        logger.error(f"Battery check failed: {e}")
        return "I couldn't check the battery."


def lock_screen() -> str:
    """Lock the screen."""
    try:
        subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], capture_output=True, timeout=5)
        return "Locking the screen."
    except Exception:
        return "I couldn't lock the screen."


def sleep_computer() -> str:
    """Put the computer to sleep."""
    try:
        subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
                       capture_output=True, timeout=5)
        return "Putting the computer to sleep."
    except Exception:
        return "I couldn't put the computer to sleep."


def shutdown_computer() -> str:
    """Shut down the computer."""
    try:
        subprocess.run(["shutdown", "/s", "/t", "5"], capture_output=True, timeout=5)
        return "Shutting down in 5 seconds."
    except Exception:
        return "I couldn't shut down the computer."


def restart_computer() -> str:
    """Restart the computer."""
    try:
        subprocess.run(["shutdown", "/r", "/t", "5"], capture_output=True, timeout=5)
        return "Restarting in 5 seconds."
    except Exception:
        return "I couldn't restart the computer."


def system_tts(text: str) -> bool:
    """Speak text using Windows SAPI."""
    try:
        ps_cmd = (
            f"Add-Type -AssemblyName System.Speech; "
            f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f'$s.Speak("{text}")'
        )
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, timeout=60)
        return True
    except Exception:
        return False


def send_notification(title: str, message: str) -> str:
    """Send a Windows notification."""
    try:
        # Try plyer first
        from plyer import notification as plyer_notif
        plyer_notif.notify(title=title, message=message, timeout=5)
        return f"Notification sent: {title}"
    except ImportError:
        # Fallback to PowerShell toast
        try:
            ps_cmd = (
                f"[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
                f"ContentType = WindowsRuntime] | Out-Null; "
                f'$template = "<toast><visual><binding template=\\"ToastText02\\"><text id=\\"1\\">{title}</text>'
                f'<text id=\\"2\\">{message}</text></binding></visual></toast>"; '
                f"$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; $xml.LoadXml($template); "
                f"$toast = [Windows.UI.Notifications.ToastNotification]::new($xml); "
                f'[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("HIK").Show($toast)'
            )
            subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, timeout=5)
            return f"Notification sent: {title}"
        except Exception:
            return "I couldn't send the notification."
