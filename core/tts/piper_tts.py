"""
HIK — Piper TTS engine.
High-quality offline text-to-speech using Piper ONNX models.
Fully offline, natural-sounding English voice.
"""

import subprocess
import tempfile
from pathlib import Path
from typing import Optional

import numpy as np

from core.tts.engine import TTSEngine
from core.audio.audio_utils import load_wav, int16_to_float32
from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


class PiperTTS(TTSEngine):
    """
    Piper text-to-speech engine using ONNX models.

    Features:
    - High-quality, natural-sounding speech
    - Fully offline after model download
    - Configurable voice model and speed
    - Uses piper-tts CLI or Python API
    """

    def __init__(self):
        super().__init__(name="piper")
        self._voice = get_config("tts.piper.voice", "en_US-lessac-medium")
        self._speed = get_config("tts.piper.speed", 1.0)
        self._sample_rate = 22050  # Piper outputs 22050Hz

        # Check availability
        self._check_availability()

        logger.info(
            f"PiperTTS initialized — voice={self._voice}, "
            f"speed={self._speed}, available={self._is_available}"
        )

    def _check_availability(self):
        """Check if piper-tts is installed and working."""
        try:
            import piper
            self._is_available = True
        except ImportError:
            # Try CLI fallback
            try:
                result = subprocess.run(
                    ["piper", "--help"],
                    capture_output=True, timeout=5,
                )
                self._is_available = True
            except (FileNotFoundError, subprocess.TimeoutExpired):
                self._is_available = False
                logger.debug("Piper TTS not available (not installed)")

    def synthesize(self, text: str) -> Optional[np.ndarray]:
        """
        Synthesize speech using Piper.

        Args:
            text: Text to speak.

        Returns:
            Audio data as int16 numpy array, or None on failure.
        """
        if not self._is_available:
            return None

        if not text or not text.strip():
            return None

        # Try Python API first
        audio = self._synthesize_python(text)
        if audio is not None:
            return audio

        # Fallback to CLI
        return self._synthesize_cli(text)

    def _synthesize_python(self, text: str) -> Optional[np.ndarray]:
        """Synthesize using piper Python package."""
        try:
            from piper import PiperVoice

            # Download/load voice model
            voice = PiperVoice.load(self._voice)

            # Synthesize to WAV bytes
            audio_segments = []
            for audio_bytes in voice.synthesize_stream_raw(text):
                segment = np.frombuffer(audio_bytes, dtype=np.int16)
                audio_segments.append(segment)

            if audio_segments:
                audio = np.concatenate(audio_segments)
                self._sample_rate = voice.config.sample_rate
                logger.debug(f"Piper synthesized {len(audio)} samples via Python API")
                return audio

        except ImportError:
            pass
        except Exception as e:
            logger.debug(f"Piper Python synthesis failed: {e}")

        return None

    def _synthesize_cli(self, text: str) -> Optional[np.ndarray]:
        """Synthesize using piper CLI."""
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = tmp.name

            # Run piper CLI
            process = subprocess.run(
                ["piper", "--model", self._voice, "--output_file", tmp_path],
                input=text,
                capture_output=True,
                text=True,
                timeout=30,
            )

            if process.returncode == 0 and Path(tmp_path).exists():
                audio, sr = load_wav(tmp_path)
                self._sample_rate = sr
                logger.debug(f"Piper synthesized {len(audio)} samples via CLI")
                return audio
            else:
                logger.debug(f"Piper CLI failed: {process.stderr}")

        except (FileNotFoundError, subprocess.TimeoutExpired) as e:
            logger.debug(f"Piper CLI error: {e}")
        except Exception as e:
            logger.debug(f"Piper CLI synthesis failed: {e}")
        finally:
            # Clean up temp file
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except Exception:
                pass

        return None

    def get_sample_rate(self) -> int:
        """Piper outputs at 22050Hz (model-dependent)."""
        return self._sample_rate

    def set_speed(self, speed: float):
        """Update speech speed."""
        self._speed = max(0.5, min(2.0, speed))
        logger.info(f"Piper speed set to {self._speed}")

    def get_status(self) -> dict:
        status = super().get_status()
        status.update({
            "voice": self._voice,
            "speed": self._speed,
        })
        return status
