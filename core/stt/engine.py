"""
HIK — Abstract STT (Speech-to-Text) engine interface.
All STT engines (Whisper, Vosk) implement this base class.
"""

from abc import ABC, abstractmethod
from typing import Optional

import numpy as np

from utils.logger import get_logger

logger = get_logger(__name__)


class STTEngine(ABC):
    """
    Abstract base class for speech-to-text engines.

    All STT implementations must provide:
    - load_model(): Initialize and load the model
    - transcribe(): Convert audio to text
    - unload_model(): Release model memory

    Properties:
    - name: Engine identifier
    - is_loaded: Whether the model is ready
    """

    def __init__(self, name: str):
        self._name = name
        self._is_loaded = False

    @property
    def name(self) -> str:
        """Engine identifier (e.g., 'whisper', 'vosk')."""
        return self._name

    @property
    def is_loaded(self) -> bool:
        """Whether the model is currently loaded and ready."""
        return self._is_loaded

    @abstractmethod
    def load_model(self) -> bool:
        """
        Load the STT model into memory.

        Returns:
            True if loaded successfully.
        """
        pass

    @abstractmethod
    def transcribe(self, audio_data: np.ndarray, sample_rate: int = 16000) -> Optional[str]:
        """
        Transcribe audio data to text.

        Args:
            audio_data: Audio samples as numpy array (int16 or float32).
            sample_rate: Sample rate of the audio in Hz.

        Returns:
            Transcribed text, or None if transcription failed.
        """
        pass

    @abstractmethod
    def unload_model(self):
        """Unload the model from memory to free resources."""
        pass

    def get_status(self) -> dict:
        """Get engine status."""
        return {
            "name": self._name,
            "is_loaded": self._is_loaded,
        }
