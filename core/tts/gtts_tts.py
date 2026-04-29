"""
HIK — Google Translate TTS (gTTS) engine.
Free online text-to-speech — no API key required.
Falls back gracefully when offline.
"""

import io
import tempfile
from pathlib import Path
from typing import Optional

import numpy as np

from core.tts.engine import TTSEngine
from core.audio.audio_utils import resample
from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


class GoogleTTS(TTSEngine):
    """
    Google Translate TTS engine.

    Features:
    - Free, no API key required
    - Needs internet connection
    - Supports multiple languages
    - MP3 output → converted to WAV for playback
    - Graceful failure when offline
    """

    def __init__(self):
        super().__init__(name="gtts")
        self._language = get_config("tts.gtts.language", "en")
        self._slow = get_config("tts.gtts.slow", False)
        self._sample_rate = 22050  # gTTS outputs MP3, we decode to this

        # Check if gTTS is installed
        try:
            from gtts import gTTS as _gTTS
            self._is_available = True
        except ImportError:
            self._is_available = False
            logger.debug("gTTS not installed — pip install gTTS")

        logger.info(
            f"GoogleTTS initialized — language={self._language}, "
            f"available={self._is_available}"
        )

    def synthesize(self, text: str) -> Optional[np.ndarray]:
        """
        Synthesize speech using Google Translate TTS.

        Args:
            text: Text to speak.

        Returns:
            Audio data as int16 numpy array, or None on failure.
        """
        if not self._is_available:
            return None

        if not text or not text.strip():
            return None

        try:
            from gtts import gTTS

            # Generate MP3
            tts = gTTS(text=text, lang=self._language, slow=self._slow)

            # Save to temp file
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp_path = tmp.name
                tts.write_to_fp(tmp)

            # Convert MP3 to WAV using available decoder
            audio = self._decode_mp3(tmp_path)

            # Clean up
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except Exception:
                pass

            if audio is not None:
                logger.debug(f"gTTS synthesized {len(audio)} samples")
            return audio

        except Exception as e:
            logger.warning(f"gTTS synthesis failed: {e}")
            return None

    def _decode_mp3(self, mp3_path: str) -> Optional[np.ndarray]:
        """
        Decode MP3 file to numpy audio array.
        Tries multiple decoders: pydub → ffmpeg → scipy.

        Args:
            mp3_path: Path to MP3 file.

        Returns:
            Audio as int16 numpy array, or None.
        """
        # Method 1: pydub (if available)
        try:
            from pydub import AudioSegment
            audio_seg = AudioSegment.from_mp3(mp3_path)
            audio_seg = audio_seg.set_channels(1).set_frame_rate(self._sample_rate)
            samples = np.array(audio_seg.get_array_of_samples(), dtype=np.int16)
            return samples
        except ImportError:
            pass
        except Exception as e:
            logger.debug(f"pydub decode failed: {e}")

        # Method 2: ffmpeg subprocess
        try:
            import subprocess
            wav_path = mp3_path.replace(".mp3", ".wav")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", mp3_path,
                    "-ar", str(self._sample_rate),
                    "-ac", "1", "-f", "wav", wav_path,
                ],
                capture_output=True, timeout=10,
            )
            if Path(wav_path).exists():
                from core.audio.audio_utils import load_wav
                audio, sr = load_wav(wav_path)
                Path(wav_path).unlink(missing_ok=True)
                self._sample_rate = sr
                return audio
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        except Exception as e:
            logger.debug(f"ffmpeg decode failed: {e}")

        # Method 3: afplay on macOS (just play directly, return None for caching)
        logger.warning("No MP3 decoder available (install pydub or ffmpeg)")
        return None

    def get_sample_rate(self) -> int:
        """gTTS output sample rate after decoding."""
        return self._sample_rate

    def get_status(self) -> dict:
        status = super().get_status()
        status.update({
            "language": self._language,
            "slow": self._slow,
            "needs_internet": True,
        })
        return status
