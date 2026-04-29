"""Tests for TTS — manager fallback, cache, engine init."""

import sys
import hashlib
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))


class TestTTSManager:
    def test_init(self):
        from core.tts import TTSManager
        mgr = TTSManager()
        assert mgr is not None

    def test_status(self):
        from core.tts import TTSManager
        mgr = TTSManager()
        status = mgr.get_status()
        assert "engines" in status
        assert "piper" in status["engines"]
        assert "gtts" in status["engines"]
        assert "system" in status["engines"]

    def test_cache_key_deterministic(self):
        from core.tts import TTSManager
        mgr = TTSManager()
        k1 = mgr._cache_key("hello world")
        k2 = mgr._cache_key("hello world")
        assert k1 == k2
        assert len(k1) == 64  # SHA256 hex

    def test_cache_key_different_for_different_text(self):
        from core.tts import TTSManager
        mgr = TTSManager()
        k1 = mgr._cache_key("hello")
        k2 = mgr._cache_key("goodbye")
        assert k1 != k2

    def test_cache_stats(self):
        from core.tts import TTSManager
        mgr = TTSManager()
        stats = mgr.get_cache_stats()
        assert "entries" in stats
        assert "max_mb" in stats
        assert stats["entries"] >= 0

    def test_stop_no_error(self):
        from core.tts import TTSManager
        mgr = TTSManager()
        mgr.stop()  # Should not raise

    def test_unload_all(self):
        from core.tts import TTSManager
        mgr = TTSManager()
        mgr.unload_all()  # Should not raise


class TestPiperTTS:
    def test_init(self):
        from core.tts.piper_tts import PiperTTS
        p = PiperTTS()
        assert p is not None

    def test_status(self):
        from core.tts.piper_tts import PiperTTS
        p = PiperTTS()
        status = p.get_status()
        assert "voice" in status
        assert "is_available" in status


class TestGoogleTTS:
    def test_init(self):
        from core.tts.gtts_tts import GoogleTTS
        g = GoogleTTS()
        assert g is not None

    def test_status(self):
        from core.tts.gtts_tts import GoogleTTS
        g = GoogleTTS()
        status = g.get_status()
        assert "language" in status
        assert "is_available" in status
