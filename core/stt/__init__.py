"""
HIK — STT Manager with auto-failover chain.
Manages multiple STT engines and automatically falls back on failure.

Failover chain: Whisper (95% accuracy) → Vosk (85% accuracy) → STTError
"""

from typing import Optional

import numpy as np

from core.stt.engine import STTEngine
from core.stt.whisper_stt import WhisperSTT
from core.stt.vosk_stt import VoskSTT
from utils.logger import get_logger
from utils.helpers import get_config
from utils.error_handler import STTError

logger = get_logger(__name__)


class STTManager:
    """
    Speech-to-Text manager with automatic failover.

    Manages the Whisper → Vosk failover chain. If the primary engine
    fails to load or transcribe, automatically tries the next engine.

    Features:
    - Configurable primary/fallback engine order
    - Auto-failover on transcription failure
    - Engine status tracking
    - Lazy model loading
    - Memory management (unload models on demand)
    """

    def __init__(self):
        primary = get_config("stt.primary", "whisper")
        fallback = get_config("stt.fallback", "vosk")

        # Initialize engines
        self._engines = {
            "whisper": WhisperSTT(),
            "vosk": VoskSTT(),
        }

        # Build failover chain based on config
        self._chain = []
        if primary in self._engines:
            self._chain.append(self._engines[primary])
        if fallback in self._engines and fallback != primary:
            self._chain.append(self._engines[fallback])

        # If config names don't match, add both
        if not self._chain:
            self._chain = [WhisperSTT(), VoskSTT()]

        self._active_engine = None  # Currently active engine name

        chain_names = [e.name for e in self._chain]
        logger.info(f"STTManager initialized — chain: {' → '.join(chain_names)}")

    @property
    def active_engine(self) -> Optional[str]:
        """Name of the currently active (last successful) engine."""
        return self._active_engine

    def transcribe(self, audio_data: np.ndarray, sample_rate: int = 16000) -> str:
        """
        Transcribe audio using the failover chain.

        Tries each engine in order. Returns the first successful result.
        Raises STTError if all engines fail.

        Args:
            audio_data: Audio samples as numpy array.
            sample_rate: Sample rate in Hz.

        Returns:
            Transcribed text.

        Raises:
            STTError: If all engines fail.
        """
        if len(audio_data) == 0:
            raise STTError("Empty audio data — nothing to transcribe")

        errors = []

        for engine in self._chain:
            try:
                result = engine.transcribe(audio_data, sample_rate)
                if result and result.strip():
                    self._active_engine = engine.name
                    return result.strip()
                else:
                    logger.debug(f"{engine.name} returned empty result, trying next...")

            except Exception as e:
                error_msg = f"{engine.name} failed: {e}"
                errors.append(error_msg)
                logger.warning(error_msg)

        # All engines failed
        error_summary = " | ".join(errors) if errors else "All engines returned empty"
        logger.error(f"STT failover exhausted: {error_summary}")
        self._active_engine = None
        raise STTError(f"Speech recognition failed: {error_summary}")

    def load_primary(self) -> bool:
        """
        Pre-load the primary engine's model.

        Returns:
            True if primary engine loaded successfully.
        """
        if self._chain:
            return self._chain[0].load_model()
        return False

    def unload_all(self):
        """Unload all engine models to free memory."""
        for engine in self._chain:
            try:
                engine.unload_model()
            except Exception as e:
                logger.error(f"Failed to unload {engine.name}: {e}")

        self._active_engine = None
        logger.info("All STT models unloaded")

    def get_engine(self, name: str) -> Optional[STTEngine]:
        """Get an engine by name."""
        return self._engines.get(name)

    def get_status(self) -> dict:
        """Get STT manager status."""
        return {
            "active_engine": self._active_engine,
            "chain": [e.name for e in self._chain],
            "engines": {
                name: engine.get_status()
                for name, engine in self._engines.items()
            },
        }
