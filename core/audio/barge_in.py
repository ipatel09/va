"""
HIK — Barge-in (voice interruption) detector.
Monitors microphone energy during TTS playback to detect user interruption.
If the user speaks while the assistant is talking, playback is interrupted.
"""

import numpy as np

from core.audio.audio_utils import calculate_rms
from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


class BargeInDetector:
    """
    Energy-based barge-in detector.

    Monitors mic RMS during TTS playback. If energy exceeds the threshold
    for a minimum number of consecutive frames, barge-in is triggered.

    Features:
    - Configurable energy threshold
    - Frame count requirement to avoid false triggers
    - Enable/disable toggle
    - Reset between speaking sessions
    """

    def __init__(self):
        self._threshold = get_config("audio.barge_in_threshold", 500)
        self._min_frames = get_config("audio.barge_in_min_frames", 3)

        self._consecutive_count = 0
        self._enabled = True
        self._is_active = False  # True during TTS playback

        logger.info(
            f"BargeInDetector initialized — threshold={self._threshold}, "
            f"min_frames={self._min_frames}"
        )

    @property
    def enabled(self) -> bool:
        """Whether barge-in detection is enabled."""
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool):
        self._enabled = value

    @property
    def is_active(self) -> bool:
        """Whether currently monitoring (during TTS playback)."""
        return self._is_active

    def start_monitoring(self):
        """Start monitoring for barge-in (call when TTS starts playing)."""
        self._consecutive_count = 0
        self._is_active = True
        logger.debug("Barge-in monitoring started")

    def stop_monitoring(self):
        """Stop monitoring for barge-in (call when TTS finishes)."""
        self._is_active = False
        self._consecutive_count = 0
        logger.debug("Barge-in monitoring stopped")

    def check(self, audio_chunk: np.ndarray) -> bool:
        """
        Check if the user is trying to interrupt (barge-in).

        Should be called with each mic audio chunk during TTS playback.

        Args:
            audio_chunk: Audio data from the microphone (int16).

        Returns:
            True if barge-in detected (user is speaking over TTS).
        """
        if not self._enabled or not self._is_active:
            return False

        rms = calculate_rms(audio_chunk)

        if rms > self._threshold:
            self._consecutive_count += 1

            if self._consecutive_count >= self._min_frames:
                logger.info(
                    f"Barge-in detected! rms={rms:.0f}, "
                    f"frames={self._consecutive_count}, "
                    f"threshold={self._threshold}"
                )
                self._consecutive_count = 0
                return True
        else:
            # Reset counter if energy drops below threshold
            self._consecutive_count = 0

        return False

    def reset(self):
        """Reset the detector state."""
        self._consecutive_count = 0

    def set_threshold(self, threshold: float):
        """
        Update the energy threshold.

        Args:
            threshold: RMS energy threshold for barge-in detection.
        """
        self._threshold = threshold
        logger.info(f"Barge-in threshold set to {threshold}")

    def get_status(self) -> dict:
        """Get current detector status."""
        return {
            "enabled": self._enabled,
            "is_active": self._is_active,
            "threshold": self._threshold,
            "min_frames": self._min_frames,
            "consecutive_count": self._consecutive_count,
        }
