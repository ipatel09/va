"""
HIK — TTS Manager with 4-level fallback and disk cache.
Manages multiple TTS engines with automatic fallback.

Fallback chain: Piper (offline) → gTTS (online) → System say/SAPI → GUI text-only
"""

import hashlib
import sys
import subprocess
from pathlib import Path
from typing import Optional

import numpy as np

from core.tts.engine import TTSEngine
from core.tts.piper_tts import PiperTTS
from core.tts.gtts_tts import GoogleTTS
from core.audio.audio_utils import (
    play_audio, stop_playback, save_wav, load_wav,
    int16_to_float32, resample,
)
from utils.logger import get_logger
from utils.helpers import get_config, get_project_root, ensure_dir
from utils.error_handler import TTSError

logger = get_logger(__name__)


class SystemTTS:
    """
    System-level TTS fallback — uses OS built-in speech.
    macOS: `say` command
    Windows: SAPI.SpVoice via PowerShell
    """

    def __init__(self):
        self.name = "system"
        self._is_mac = sys.platform == "darwin"
        self._is_windows = sys.platform == "win32"
        self.is_available = self._is_mac or self._is_windows

    def speak_blocking(self, text: str) -> bool:
        """Speak text using the OS built-in TTS (blocking)."""
        try:
            if self._is_mac:
                subprocess.run(
                    ["say", text],
                    timeout=60,
                    capture_output=True,
                )
                return True

            elif self._is_windows:
                # Use PowerShell with SAPI
                ps_cmd = (
                    f'Add-Type -AssemblyName System.Speech; '
                    f'$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
                    f'$s.Speak("{text}")'
                )
                subprocess.run(
                    ["powershell", "-Command", ps_cmd],
                    timeout=60,
                    capture_output=True,
                )
                return True

        except Exception as e:
            logger.warning(f"System TTS failed: {e}")

        return False


class TTSManager:
    """
    Text-to-Speech manager with 4-level fallback and disk caching.

    Fallback chain:
    1. Piper (offline, high quality)
    2. gTTS (online, free, no key)
    3. System TTS (macOS say / Windows SAPI)
    4. GUI text-only (returns text for display)

    Features:
    - SHA256-keyed WAV disk cache
    - LRU cache eviction at configurable max size
    - Configurable fallback chain
    - Unified speak() interface
    - Interrupt/stop support
    """

    def __init__(self):
        self._cache_enabled = get_config("tts.cache_enabled", True)
        self._cache_dir = get_project_root() / get_config("tts.cache_dir", "cache/tts")
        self._cache_max_mb = get_config("tts.cache_max_mb", 500)

        if self._cache_enabled:
            ensure_dir(self._cache_dir)

        # Initialize engines
        self._piper = PiperTTS()
        self._gtts = GoogleTTS()
        self._system = SystemTTS()

        self._active_engine = None
        self._is_speaking = False

        available = []
        if self._piper.is_available:
            available.append("piper")
        if self._gtts.is_available:
            available.append("gtts")
        if self._system.is_available:
            available.append("system")

        logger.info(
            f"TTSManager initialized — "
            f"available=[{', '.join(available)}], "
            f"cache={'on' if self._cache_enabled else 'off'}"
        )

    @property
    def is_speaking(self) -> bool:
        """Whether TTS is currently playing audio."""
        return self._is_speaking

    @property
    def active_engine(self) -> Optional[str]:
        """Name of the last engine used successfully."""
        return self._active_engine

    def speak(self, text: str) -> bool:
        """
        Speak text using the fallback chain.

        Args:
            text: Text to speak.

        Returns:
            True if speech was produced (audio or system TTS).
            False if all engines failed (text-only fallback).
        """
        if not text or not text.strip():
            return False

        text = text.strip()
        self._is_speaking = True

        try:
            # 1. Check cache
            audio = self._cache_get(text)
            if audio is not None:
                logger.debug(f"TTS cache hit for: '{text[:50]}...'")
                self._active_engine = "cache"
                play_audio(audio, 16000, blocking=True)
                return True

            # 2. Try Piper (offline)
            audio = self._try_engine(self._piper, text)
            if audio is not None:
                return True

            # 3. Try gTTS (online)
            audio = self._try_engine(self._gtts, text)
            if audio is not None:
                return True

            # 4. Try System TTS (blocking, no audio return)
            if self._system.is_available:
                logger.info("Falling back to system TTS")
                if self._system.speak_blocking(text):
                    self._active_engine = "system"
                    return True

            # 5. All failed — text-only
            logger.warning(f"All TTS engines failed — text-only: '{text[:80]}'")
            self._active_engine = None
            return False

        finally:
            self._is_speaking = False

    def _try_engine(self, engine: TTSEngine, text: str) -> Optional[np.ndarray]:
        """Try synthesizing with a specific engine."""
        if not engine.is_available:
            return None

        try:
            audio = engine.synthesize(text)
            if audio is not None and len(audio) > 0:
                self._active_engine = engine.name
                logger.info(f"TTS via {engine.name}: {len(audio)} samples")

                # Resample to 16kHz for consistent playback
                sr = engine.get_sample_rate()
                if sr != 16000:
                    audio = resample(audio, sr, 16000).astype(np.int16)

                # Cache it
                self._cache_put(text, audio)

                # Play
                play_audio(audio, 16000, blocking=True)
                return audio

        except Exception as e:
            logger.warning(f"{engine.name} TTS failed: {e}")

        return None

    def stop(self):
        """Stop any currently playing speech."""
        stop_playback()
        self._is_speaking = False
        logger.debug("TTS playback stopped")

    def unload_all(self):
        """Release all engine resources."""
        self._active_engine = None
        logger.info("TTS engines released")

    # ─── Cache ───

    def _cache_key(self, text: str) -> str:
        """Generate a cache key from text."""
        return hashlib.sha256(text.lower().encode("utf-8")).hexdigest()

    def _cache_get(self, text: str) -> Optional[np.ndarray]:
        """Get cached audio for text."""
        if not self._cache_enabled:
            return None

        key = self._cache_key(text)
        cache_file = self._cache_dir / f"{key}.wav"

        if cache_file.exists():
            try:
                audio, sr = load_wav(str(cache_file))
                return audio
            except Exception as e:
                logger.debug(f"Cache read failed: {e}")

        return None

    def _cache_put(self, text: str, audio: np.ndarray):
        """Store audio in the disk cache."""
        if not self._cache_enabled:
            return

        try:
            key = self._cache_key(text)
            cache_file = self._cache_dir / f"{key}.wav"
            save_wav(str(cache_file), audio, 16000)

            # Check cache size and evict if needed
            self._evict_if_needed()

        except Exception as e:
            logger.debug(f"Cache write failed: {e}")

    def _evict_if_needed(self):
        """Evict oldest cache files if cache exceeds max size."""
        try:
            cache_files = sorted(
                self._cache_dir.glob("*.wav"),
                key=lambda f: f.stat().st_mtime,
            )

            total_mb = sum(f.stat().st_size for f in cache_files) / (1024 * 1024)

            while total_mb > self._cache_max_mb and cache_files:
                oldest = cache_files.pop(0)
                size_mb = oldest.stat().st_size / (1024 * 1024)
                oldest.unlink()
                total_mb -= size_mb
                logger.debug(f"Cache evicted: {oldest.name} ({size_mb:.1f}MB)")

        except Exception as e:
            logger.debug(f"Cache eviction failed: {e}")

    def get_cache_stats(self) -> dict:
        """Get cache statistics."""
        try:
            cache_files = list(self._cache_dir.glob("*.wav"))
            total_bytes = sum(f.stat().st_size for f in cache_files)
            return {
                "entries": len(cache_files),
                "size_mb": round(total_bytes / (1024 * 1024), 1),
                "max_mb": self._cache_max_mb,
            }
        except Exception:
            return {"entries": 0, "size_mb": 0, "max_mb": self._cache_max_mb}

    def get_status(self) -> dict:
        """Get TTS manager status."""
        return {
            "active_engine": self._active_engine,
            "is_speaking": self._is_speaking,
            "engines": {
                "piper": self._piper.get_status(),
                "gtts": self._gtts.get_status(),
                "system": {
                    "name": "system",
                    "is_available": self._system.is_available,
                },
            },
            "cache": self.get_cache_stats() if self._cache_enabled else None,
        }
