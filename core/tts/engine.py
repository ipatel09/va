"""
HIK — Abstract TTS (Text-to-Speech) engine interface.
All TTS engines (Piper, gTTS, System) implement this base class.
"""

from abc import ABC, abstractmethod
from typing import Optional

import numpy as np

from utils.logger import get_logger

logger = get_logger(__name__)


class TTSEngine(ABC):
    """
    Abstract base class for text-to-speech engines.

    All TTS implementations must provide:
    - synthesize(): Convert text to audio
    - get_sample_rate(): Return the audio sample rate

    Properties:
    - name: Engine identifier
    - is_available: Whether the engine can be used
    """

    def __init__(self, name: str):
        self._name = name
        self._is_available = False

    @property
    def name(self) -> str:
        """Engine identifier (e.g., 'piper', 'gtts', 'system')."""
        return self._name

    @property
    def is_available(self) -> bool:
        """Whether this engine is available and functional."""
        return self._is_available

    @abstractmethod
    def synthesize(self, text: str) -> Optional[np.ndarray]:
        """
        Convert text to speech audio.

        Args:
            text: Text to speak.

        Returns:
            Audio data as int16 numpy array, or None if synthesis failed.
        """
        pass

    @abstractmethod
    def get_sample_rate(self) -> int:
        """
        Get the sample rate of synthesized audio.

        Returns:
            Sample rate in Hz.
        """
        pass

    def get_status(self) -> dict:
        """Get engine status."""
        return {
            "name": self._name,
            "is_available": self._is_available,
            "sample_rate": self.get_sample_rate(),
        }
