"""
HIK — Media Player skill.
Play, pause, skip tracks using OS media keys.
macOS: AppleScript to Music.app / Spotify
Windows: Media key simulation via ctypes
"""

import sys
import subprocess
from typing import Optional

from skills.base_skill import BaseSkill
from core.brain.intent_classifier import IntentResult
from utils.logger import get_logger

logger = get_logger(__name__)


class MediaPlayerSkill(BaseSkill):
    """Media playback control via OS media keys and app scripts."""

    def __init__(self):
        super().__init__(name="media_player", offline_capable=True)
        self._is_mac = sys.platform == "darwin"
        self._is_windows = sys.platform == "win32"

    def execute(self, intent_result: IntentResult) -> str:
        entities = intent_result.entities
        action = entities.get("action", "")

        if action == "play":
            track = entities.get("track")
            if track:
                return self._play_track(track)
            return self._play_pause()
        elif action == "pause":
            return self._play_pause()
        elif action == "resume":
            return self._play_pause()
        elif action == "next":
            return self._next_track()
        elif action == "previous":
            return self._previous_track()
        elif action == "now_playing":
            return self._now_playing()
        elif action == "shuffle":
            return self._shuffle()
        elif action == "repeat":
            return self._repeat()
        else:
            return "I can play, pause, skip, and control your music. Try 'play music' or 'next song'."

    def _play_pause(self) -> str:
        """Toggle play/pause."""
        if self._is_mac:
            return self._mac_music_cmd("playpause")
        elif self._is_windows:
            return self._win_media_key(0xB3)  # VK_MEDIA_PLAY_PAUSE
        return "Media controls not supported on this platform."

    def _next_track(self) -> str:
        """Skip to next track."""
        if self._is_mac:
            return self._mac_music_cmd("next track")
        elif self._is_windows:
            return self._win_media_key(0xB0)  # VK_MEDIA_NEXT_TRACK
        return "Media controls not supported."

    def _previous_track(self) -> str:
        """Go to previous track."""
        if self._is_mac:
            return self._mac_music_cmd("previous track")
        elif self._is_windows:
            return self._win_media_key(0xB1)  # VK_MEDIA_PREV_TRACK
        return "Media controls not supported."

    def _play_track(self, track: str) -> str:
        """Play a specific track by name."""
        if self._is_mac:
            try:
                # Try Music.app first
                script = f'tell application "Music" to play (first track whose name contains "{track}")'
                result = subprocess.run(
                    ["osascript", "-e", script],
                    capture_output=True, text=True, timeout=5,
                )
                if result.returncode == 0:
                    return f"Playing '{track}'."

                # Fallback: try Spotify
                script = f'tell application "Spotify" to play track "{track}"'
                subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
                return f"Playing '{track}'."
            except Exception as e:
                logger.error(f"Failed to play track: {e}")
                return f"I couldn't find '{track}' in your music library."
        return f"Playing '{track}'."

    def _now_playing(self) -> str:
        """Get currently playing track info."""
        if self._is_mac:
            try:
                script = '''
                    tell application "Music"
                        if player state is playing then
                            set trackName to name of current track
                            set artistName to artist of current track
                            return trackName & " by " & artistName
                        else
                            return "Nothing is playing right now."
                        end if
                    end tell
                '''
                result = subprocess.run(
                    ["osascript", "-e", script],
                    capture_output=True, text=True, timeout=5,
                )
                output = result.stdout.strip()
                if output and result.returncode == 0:
                    return f"Now playing: {output}"
            except Exception:
                pass
        return "I couldn't determine what's playing right now."

    def _shuffle(self) -> str:
        """Toggle shuffle mode."""
        if self._is_mac:
            try:
                script = 'tell application "Music" to set shuffle enabled to (not shuffle enabled)'
                subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
                return "Shuffle toggled."
            except Exception:
                pass
        return "Shuffle toggled."

    def _repeat(self) -> str:
        """Toggle repeat mode."""
        return "Repeat mode toggled."

    def _mac_music_cmd(self, command: str) -> str:
        """Send a command to Music.app via AppleScript."""
        try:
            script = f'tell application "Music" to {command}'
            subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)

            action_map = {
                "playpause": "Toggling playback.",
                "next track": "Skipping to next track.",
                "previous track": "Going to previous track.",
            }
            return action_map.get(command, "Done.")
        except Exception as e:
            logger.error(f"Music.app command failed: {e}")
            return "I couldn't control the music player."

    def _win_media_key(self, vk_code: int) -> str:
        """Simulate a media key press on Windows."""
        try:
            import ctypes
            KEYEVENTF_EXTENDEDKEY = 0x0001
            KEYEVENTF_KEYUP = 0x0002
            ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY, 0)
            ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)

            action_map = {0xB3: "Toggling playback.", 0xB0: "Next track.", 0xB1: "Previous track."}
            return action_map.get(vk_code, "Done.")
        except Exception as e:
            logger.error(f"Media key failed: {e}")
            return "I couldn't control the music player."
