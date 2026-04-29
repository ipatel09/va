"""
HIK — Vosk STT engine.
Lightweight offline speech-to-text using Vosk (~40MB model).
Auto-downloads model on first use. Fast and CPU-friendly.
"""

import os
import json
import threading
from pathlib import Path
from typing import Optional

import numpy as np

from core.stt.engine import STTEngine
from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


class VoskSTT(STTEngine):
    """
    Vosk speech-to-text engine.

    Features:
    - Lightweight (~40MB model size)
    - Fully offline after model download
    - Auto-downloads model from alphacephei.com
    - CPU-friendly, low memory
    - JSON result parsing
    - Thread-safe transcription
    """

    def __init__(self):
        super().__init__(name="vosk")
        self._model_name = get_config("stt.vosk.model_name", "vosk-model-small-en-us-0.15")
        self._language = get_config("stt.vosk.language", "en")
        self._model = None
        self._lock = threading.Lock()

        # Model storage path
        self._model_dir = Path.home() / ".cache" / "vosk"

        logger.info(
            f"VoskSTT initialized — model={self._model_name}, "
            f"language={self._language}"
        )

    def load_model(self) -> bool:
        """
        Load Vosk model. Downloads automatically if not present.

        Returns:
            True if loaded successfully.
        """
        with self._lock:
            if self._is_loaded:
                return True

            try:
                from vosk import Model, SetLogLevel

                # Suppress Vosk's verbose logging
                SetLogLevel(-1)

                model_path = self._model_dir / self._model_name

                if not model_path.exists():
                    logger.info(f"Downloading Vosk model '{self._model_name}'...")
                    self._download_model()

                if not model_path.exists():
                    logger.error(f"Vosk model not found at {model_path}")
                    return False

                logger.info(f"Loading Vosk model from {model_path}...")
                self._model = Model(str(model_path))
                self._is_loaded = True
                logger.info("Vosk model loaded successfully")
                return True

            except ImportError:
                logger.error("vosk not installed — pip install vosk")
                return False
            except Exception as e:
                logger.error(f"Vosk model load failed: {e}")
                return False

    def _download_model(self):
        """Download the Vosk model from the official repository."""
        try:
            import urllib.request
            import zipfile

            self._model_dir.mkdir(parents=True, exist_ok=True)

            url = f"https://alphacephei.com/vosk/models/{self._model_name}.zip"
            zip_path = self._model_dir / f"{self._model_name}.zip"

            logger.info(f"Downloading from {url}...")
            urllib.request.urlretrieve(url, str(zip_path))

            logger.info("Extracting model...")
            with zipfile.ZipFile(str(zip_path), 'r') as zf:
                zf.extractall(str(self._model_dir))

            # Clean up zip file
            zip_path.unlink()
            logger.info(f"Vosk model downloaded to {self._model_dir / self._model_name}")

        except Exception as e:
            logger.error(f"Vosk model download failed: {e}")

    def transcribe(self, audio_data: np.ndarray, sample_rate: int = 16000) -> Optional[str]:
        """
        Transcribe audio using Vosk.

        Args:
            audio_data: Audio samples (int16 numpy array preferred).
            sample_rate: Sample rate in Hz.

        Returns:
            Transcribed text, or None on failure.
        """
        # Lazy-load model
        if not self._is_loaded:
            if not self.load_model():
                return None

        try:
            from vosk import KaldiRecognizer

            # Convert to int16 if needed
            if audio_data.dtype != np.int16:
                if audio_data.dtype == np.float32:
                    audio_int16 = (np.clip(audio_data, -1.0, 1.0) * 32767).astype(np.int16)
                else:
                    audio_int16 = audio_data.astype(np.int16)
            else:
                audio_int16 = audio_data

            # Create recognizer
            recognizer = KaldiRecognizer(self._model, sample_rate)

            # Feed audio
            audio_bytes = audio_int16.tobytes()
            recognizer.AcceptWaveform(audio_bytes)

            # Get final result
            result = json.loads(recognizer.FinalResult())
            text = result.get("text", "").strip()

            if text:
                logger.info(f"Vosk transcribed: '{text}'")
                return text
            else:
                logger.debug("Vosk returned empty transcription")
                return None

        except Exception as e:
            logger.error(f"Vosk transcription failed: {e}")
            return None

    def unload_model(self):
        """Unload Vosk model to free memory."""
        with self._lock:
            self._model = None
            self._is_loaded = False
            logger.info("Vosk model unloaded")

    def get_status(self) -> dict:
        """Get Vosk engine status."""
        status = super().get_status()
        model_path = self._model_dir / self._model_name
        status.update({
            "model_name": self._model_name,
            "language": self._language,
            "model_downloaded": model_path.exists(),
            "model_path": str(model_path),
        })
        return status
