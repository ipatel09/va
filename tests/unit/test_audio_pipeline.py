"""Tests for audio pipeline — chimes, RMS, barge-in, format conversion."""

import sys
import numpy as np
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))


class TestAudioUtils:
    def test_generate_wake_chime(self):
        from core.audio.audio_utils import generate_wake_chime
        chime = generate_wake_chime()
        assert isinstance(chime, np.ndarray)
        assert chime.dtype == np.int16
        assert len(chime) > 0

    def test_generate_error_chime(self):
        from core.audio.audio_utils import generate_error_chime
        chime = generate_error_chime()
        assert isinstance(chime, np.ndarray)
        assert len(chime) > 0

    def test_generate_bye_chime(self):
        from core.audio.audio_utils import generate_bye_chime
        chime = generate_bye_chime()
        assert isinstance(chime, np.ndarray)
        assert len(chime) > 0

    def test_calculate_rms_silence(self):
        from core.audio.audio_utils import calculate_rms
        silence = np.zeros(1024, dtype=np.int16)
        rms = calculate_rms(silence)
        assert rms == 0.0

    def test_calculate_rms_loud(self):
        from core.audio.audio_utils import calculate_rms
        loud = (np.ones(1024) * 10000).astype(np.int16)
        rms = calculate_rms(loud)
        assert rms > 5000

    def test_float_to_int16(self):
        from core.audio.audio_utils import float32_to_int16
        f = np.array([0.0, 0.5, -0.5, 1.0], dtype=np.float32)
        result = float32_to_int16(f)
        assert result.dtype == np.int16
        assert result[0] == 0

    def test_int16_to_float(self):
        from core.audio.audio_utils import int16_to_float32
        i = np.array([0, 16384, -16384], dtype=np.int16)
        result = int16_to_float32(i)
        assert result.dtype == np.float32
        assert abs(result[0]) < 0.001

    def test_resample(self):
        from core.audio.audio_utils import resample
        audio = np.zeros(16000, dtype=np.int16)  # 1s at 16kHz
        resampled = resample(audio, 16000, 8000)
        assert len(resampled) == 8000


class TestBargeIn:
    def test_init(self):
        from core.audio.barge_in import BargeInDetector
        bi = BargeInDetector()
        assert bi is not None

    def test_silence_no_barge_in(self, silence_audio):
        from core.audio.barge_in import BargeInDetector
        bi = BargeInDetector()
        bi.start_monitoring()
        # Feed multiple silent chunks
        for _ in range(10):
            chunk = silence_audio[:1024]
            result = bi.check(chunk)
        assert result == False
        bi.stop_monitoring()

    def test_loud_triggers_barge_in(self, loud_audio):
        from core.audio.barge_in import BargeInDetector
        bi = BargeInDetector()
        bi.start_monitoring()
        # Feed loud chunks — should trigger after min_frames
        triggered = False
        for _ in range(10):
            chunk = loud_audio[:1024]
            if bi.check(chunk):
                triggered = True
                break
        assert triggered == True
        bi.stop_monitoring()

    def test_set_threshold(self):
        from core.audio.barge_in import BargeInDetector
        bi = BargeInDetector()
        bi.set_threshold(1000)
        assert bi._threshold == 1000
