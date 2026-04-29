"""
HIK — Whisper STT engine.
High-accuracy offline speech-to-text using OpenAI's Whisper model.
Models auto-download on first use. Configurable model size (tiny/base/small).
"""

import threading
from typing import Optional

import numpy as np

from core.stt.engine import STTEngine
from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


class WhisperSTT(STTEngine):
    """
    OpenAI Whisper speech-to-text engine.

    Features:
    - High accuracy (~95% for small model)
    - Fully offline after model download
    - Configurable model size: tiny (39MB), base (74MB), small (244MB)
    - Auto-downloads model on first use
    - Thread-safe transcription
    - Lazy model loading
    """

    def __init__(self):
        super().__init__(name="whisper")
        self._model_size = get_config("stt.whisper.model_size", "small")
        self._language = get_config("stt.whisper.language", "en")
        self._model = None
        self._lock = threading.Lock()

        logger.info(
            f"WhisperSTT initialized — model_size={self._model_size}, "
            f"language={self._language}"
        )

    def load_model(self) -> bool:
        """
        Load Whisper model. Downloads on first use.

        Returns:
            True if loaded successfully.
        """
        with self._lock:
            if self._is_loaded:
                return True

            try:
                import whisper

                logger.info(f"Loading Whisper model '{self._model_size}'...")
                self._model = whisper.load_model(self._model_size)
                self._is_loaded = True
                logger.info(f"Whisper model '{self._model_size}' loaded successfully")
                return True

            except ImportError:
                logger.error(
                    "openai-whisper not installed — "
                    "pip install openai-whisper"
                )
                return False
            except Exception as e:
                logger.error(f"Whisper model load failed: {e}")
                return False

    def transcribe(self, audio_data: np.ndarray, sample_rate: int = 16000) -> Optional[str]:
        """
        Transcribe audio using Whisper.

        Args:
            audio_data: Audio samples (int16 or float32 numpy array).
            sample_rate: Sample rate in Hz (Whisper expects 16kHz).

        Returns:
            Transcribed text, or None on failure.
        """
        # Lazy-load model
        if not self._is_loaded:
            if not self.load_model():
                return None

        try:
            # Convert to float32 [-1.0, 1.0] — Whisper's expected format
            if audio_data.dtype == np.int16:
                audio_float = audio_data.astype(np.float32) / 32768.0
            elif audio_data.dtype == np.float32:
                audio_float = audio_data
            else:
                audio_float = audio_data.astype(np.float32)

            # Resample if not 16kHz
            if sample_rate != 16000:
                import whisper
                audio_float = whisper.audio.resample(audio_float, sample_rate, 16000)

            # Transcribe
            result = self._model.transcribe(
                audio_float,
                language=self._language,
                fp16=False,  # Safer on CPU / Apple Silicon
            )

            text = result.get("text", "").strip()

            if text:
                logger.info(f"Whisper transcribed: '{text}'")
                return text
            else:
                logger.debug("Whisper returned empty transcription")
                return None

        except Exception as e:
            logger.error(f"Whisper transcription failed: {e}")
            return None

    def unload_model(self):
        """Unload Whisper model to free memory."""
        with self._lock:
            self._model = None
            self._is_loaded = False
            logger.info("Whisper model unloaded")

    def get_status(self) -> dict:
        """Get Whisper engine status."""
        status = super().get_status()
        status.update({
            "model_size": self._model_size,
            "language": self._language,
        })
        return status
