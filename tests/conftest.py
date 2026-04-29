"""
HIK — Shared test fixtures and mocks.
"""

import sys
import pytest
import numpy as np
from pathlib import Path
from unittest.mock import MagicMock, patch

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def sample_audio():
    """Generate 1 second of 16kHz int16 silence + tone."""
    sr = 16000
    t = np.linspace(0, 1.0, sr, dtype=np.float32)
    tone = (np.sin(2 * np.pi * 440 * t) * 16000).astype(np.int16)
    return tone


@pytest.fixture
def silence_audio():
    """Generate 1 second of pure silence."""
    return np.zeros(16000, dtype=np.int16)


@pytest.fixture
def loud_audio():
    """Generate 1 second of loud noise (high RMS)."""
    return (np.random.randn(16000) * 10000).astype(np.int16)


@pytest.fixture
def mock_mic():
    """Mock microphone that yields pre-loaded chunks."""
    mic = MagicMock()
    mic.start = MagicMock()
    mic.stop = MagicMock()
    mic.flush = MagicMock()
    mic.set_audio_callback = MagicMock()
    mic.read_chunk = MagicMock(return_value=np.zeros(1024, dtype=np.int16))
    return mic


@pytest.fixture
def mock_stt():
    """Mock STT manager."""
    stt = MagicMock()
    stt.transcribe = MagicMock(return_value="hello")
    stt.unload_all = MagicMock()
    return stt


@pytest.fixture
def mock_tts():
    """Mock TTS manager."""
    tts = MagicMock()
    tts.speak = MagicMock()
    tts.stop = MagicMock()
    tts.unload_all = MagicMock()
    return tts


@pytest.fixture
def tmp_config(tmp_path):
    """Create a temporary settings.yaml for testing."""
    config = tmp_path / "config"
    config.mkdir()
    settings = config / "settings.yaml"
    settings.write_text("""
app:
  name: HIK-Test
  version: 0.0.1
audio:
  sample_rate: 16000
  channels: 1
  silence_threshold: 300
  silence_timeout_sec: 2.0
memory:
  context_window_size: 5
""")
    return tmp_path
