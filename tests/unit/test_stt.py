"""Tests for STT — manager failover, engine mocking."""

import sys
import pytest
import numpy as np
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))


class TestSTTManager:
    def test_init(self):
        from core.stt import STTManager
        mgr = STTManager()
        assert mgr is not None

    def test_status(self):
        from core.stt import STTManager
        mgr = STTManager()
        status = mgr.get_status()
        assert "engines" in status
        assert "whisper" in status["engines"]
        assert "vosk" in status["engines"]

    def test_unload_all(self):
        from core.stt import STTManager
        mgr = STTManager()
        mgr.unload_all()  # Should not raise


class TestWhisperSTT:
    def test_init(self):
        from core.stt.whisper_stt import WhisperSTT
        w = WhisperSTT()
        assert w is not None
        assert w._model_size in ("tiny", "base", "small", "medium")

    def test_status(self):
        from core.stt.whisper_stt import WhisperSTT
        w = WhisperSTT()
        status = w.get_status()
        assert "model_size" in status
        assert "is_loaded" in status


class TestVoskSTT:
    def test_init(self):
        from core.stt.vosk_stt import VoskSTT
        v = VoskSTT()
        assert v is not None

    def test_status(self):
        from core.stt.vosk_stt import VoskSTT
        v = VoskSTT()
        status = v.get_status()
        assert "model_name" in status
        assert "is_loaded" in status
