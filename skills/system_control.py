"""
HIK — System Control skill.
Opens/closes apps, adjusts volume and brightness, takes screenshots, checks battery.
"""

from skills.base_skill import BaseSkill
from core.brain.intent_classifier import IntentResult
import core.platform as platform
from utils.logger import get_logger

logger = get_logger(__name__)


class SystemControlSkill(BaseSkill):
    """System control skill — apps, volume, brightness, screenshots, battery, power."""

    def __init__(self):
        super().__init__(name="system_control", offline_capable=True)

    def execute(self, intent_result: IntentResult) -> str:
        entities = intent_result.entities
        action = entities.get("action", "")

        # App management
        if action == "open":
            return platform.open_app(entities.get("target", ""))
        elif action == "close":
            return platform.close_app(entities.get("target", ""))

        # Volume
        elif action == "set_volume":
            return platform.set_volume(entities.get("value", 50))
        elif action == "volume_up":
            return platform.volume_up()
        elif action == "volume_down":
            return platform.volume_down()
        elif action == "mute":
            return platform.mute()
        elif action == "unmute":
            return platform.unmute()

        # Brightness
        elif action == "set_brightness":
            return platform.set_brightness(entities.get("value", 50))
        elif action == "brightness_up":
            return platform.brightness_up()
        elif action == "brightness_down":
            return platform.brightness_down()

        # Screenshot
        elif action == "screenshot":
            return platform.take_screenshot()

        # Battery
        elif action == "battery":
            return platform.get_battery()

        # Power controls
        elif action == "lock":
            return platform.lock_screen()
        elif action == "sleep":
            return platform.sleep_computer()
        elif action == "shutdown":
            return platform.shutdown_computer()
        elif action == "restart":
            return platform.restart_computer()

        # Notification
        elif action == "notification":
            return platform.send_notification("HIK", entities.get("message", ""))

        else:
            return f"I'm not sure how to do '{action}'. Try 'open Chrome' or 'set volume to 50'."
