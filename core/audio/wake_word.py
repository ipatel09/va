"""
HIK — Wake word detection using OpenWakeWord.
Listens for "Hey Jarvis" with configurable sensitivity.
Model is lazy-loaded on first use with automatic ONNX download.
"""

import threading
from typing import Optional, Callable

import numpy as np

from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


class WakeWordDetector:
    """
    Wake word detection using OpenWakeWord.

    Features:
    - "Hey Jarvis" detection with configurable sensitivity
    - Automatic ONNX model download for macOS ARM64 compatibility
    - Lazy model loading (loads on first audio chunk)
    - Thread-safe detection
    - Callback on detection
    - Model unloading for memory management
    - Graceful fallback: ONNX → tflite → disabled
    """

    def __init__(self):
        self._model_name = get_config("wake_word.model_name", "hey_jarvis")
        self._sensitivity = get_config("wake_word.sensitivity", 0.5)

        self._model = None
        self._is_loaded = False
        self._load_failed = False  # Prevents retry spam on every chunk
        self._lock = threading.Lock()
        self._on_detected = None  # Callback when wake word heard
        self._enabled = True

        logger.info(
            f"WakeWordDetector initialized — model={self._model_name}, "
            f"sensitivity={self._sensitivity}"
        )

    @property
    def is_loaded(self) -> bool:
        """Whether the wake word model is loaded."""
        return self._is_loaded

    @property
    def enabled(self) -> bool:
        """Whether detection is enabled."""
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool):
        """Enable or disable wake word detection."""
        self._enabled = value
        logger.info(f"Wake word detection {'enabled' if value else 'disabled'}")

    def on_detected(self, callback: Callable[[], None]) -> None:
        """
        Register a callback for when the wake word is detected.

        Args:
            callback: Function to call when "Hey Jarvis" is heard.
        """
        self._on_detected = callback

    def _ensure_onnx_models(self) -> bool:
        """
        Download ONNX wake word models if not already present.
        OpenWakeWord ships .tflite by default; ONNX models must be fetched
        separately for macOS ARM64 compatibility.

        Returns:
            True if ONNX models are available after this call.
        """
        import os

        try:
            import openwakeword
            pkg_dir = os.path.dirname(openwakeword.__file__)
            models_dir = os.path.join(pkg_dir, "resources", "models")

            # Check if any ONNX model already exists
            if os.path.isdir(models_dir):
                onnx_files = [f for f in os.listdir(models_dir) if f.endswith(".onnx")]
                if onnx_files:
                    logger.debug(f"ONNX models found: {onnx_files}")
                    return True

            # Download ONNX models from openwakeword's GitHub releases
            logger.info("Downloading ONNX wake word models (one-time setup)...")
            from openwakeword.utils import download_models
            download_models()

            # Verify download
            if os.path.isdir(models_dir):
                onnx_files = [f for f in os.listdir(models_dir) if f.endswith(".onnx")]
                if onnx_files:
                    logger.info(f"ONNX models downloaded: {onnx_files}")
                    return True

            logger.warning("download_models() completed but no ONNX files found")
            return False

        except Exception as e:
            logger.warning(f"ONNX model download failed: {e}")
            return False

    def load_model(self) -> bool:
        """
        Load the wake word model.

        Strategy (production-level):
        1. Ensure ONNX models are downloaded
        2. Try loading with ONNX inference (works on macOS ARM64)
        3. Fall back to tflite inference (Linux/Windows with tflite-runtime)
        4. If all fail, disable wake word gracefully — log once, no spam

        Returns:
            True if loaded successfully.
        """
        with self._lock:
            if self._is_loaded:
                return True

            try:
                from openwakeword.model import Model

                # ─── Attempt 1: ONNX (preferred for macOS ARM64) ───
                has_onnx = self._ensure_onnx_models()

                if has_onnx:
                    try:
                        self._model = Model(
                            wakeword_models=[self._model_name],
                            inference_framework="onnx",
                        )
                        self._is_loaded = True
                        logger.info(
                            f"Wake word model loaded (ONNX): {self._model_name}"
                        )
                        return True
                    except Exception as e:
                        logger.warning(f"ONNX model load failed: {e}")

                # ─── Attempt 2: tflite (Linux/Windows) ───
                try:
                    self._model = Model(
                        wakeword_models=[self._model_name],
                        inference_framework="tflite",
                    )
                    self._is_loaded = True
                    logger.info(
                        f"Wake word model loaded (tflite): {self._model_name}"
                    )
                    return True
                except Exception as e:
                    logger.warning(f"tflite model load failed: {e}")

                # ─── All strategies exhausted ───
                logger.error(
                    "Wake word detection unavailable — "
                    "neither ONNX nor tflite runtime could load the model. "
                    "Use the GUI button or keyboard shortcut to trigger manually."
                )
                self._load_failed = True
                return False

            except ImportError:
                logger.error(
                    "openwakeword not installed — "
                    "pip install openwakeword onnxruntime"
                )
                self._load_failed = True
                return False
            except Exception as e:
                logger.error(f"Wake word initialization failed: {e}")
                self._load_failed = True
                return False

    def unload_model(self):
        """Unload the wake word model to free memory."""
        with self._lock:
            self._model = None
            self._is_loaded = False
            self._load_failed = False
            logger.info("Wake word model unloaded")

    def process_audio(self, audio_chunk: np.ndarray) -> bool:
        """
        Process an audio chunk for wake word detection.

        Args:
            audio_chunk: Audio data as int16 numpy array (16kHz mono).

        Returns:
            True if wake word was detected in this chunk.
        """
        if not self._enabled:
            return False

        # Don't retry if loading already failed permanently
        if self._load_failed:
            return False

        # Lazy-load model on first use
        if not self._is_loaded:
            if not self.load_model():
                return False

        try:
            # OpenWakeWord expects int16 audio
            prediction = self._model.predict(audio_chunk)

            # Check prediction scores for our wake word
            for model_name, score in prediction.items():
                if score > self._sensitivity:
                    logger.info(
                        f"Wake word detected! model={model_name}, "
                        f"score={score:.3f}, threshold={self._sensitivity}"
                    )

                    # Reset model state to avoid double-triggers
                    self._model.reset()

                    # Fire callback
                    if self._on_detected:
                        try:
                            self._on_detected()
                        except Exception as e:
                            logger.error(f"Wake word callback failed: {e}")

                    return True

        except Exception as e:
            logger.error(f"Wake word processing error: {e}")

        return False

    def set_sensitivity(self, sensitivity: float):
        """
        Update wake word sensitivity.

        Args:
            sensitivity: 0.0 (least sensitive) to 1.0 (most sensitive).
        """
        self._sensitivity = max(0.0, min(1.0, sensitivity))
        logger.info(f"Wake word sensitivity set to {self._sensitivity}")

    def get_status(self) -> dict:
        """Get current wake word detector status."""
        return {
            "model": self._model_name,
            "sensitivity": self._sensitivity,
            "is_loaded": self._is_loaded,
            "load_failed": self._load_failed,
            "enabled": self._enabled,
        }
