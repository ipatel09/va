"""Tests for pipeline FSM — state transitions, follow-up, error recovery."""

import sys
import pytest
import numpy as np
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from core.pipeline import Pipeline, PipelineState


class TestPipelineStates:
    @pytest.fixture(autouse=True)
    def setup(self, mock_mic, mock_stt, mock_tts):
        ww = MagicMock()
        ww.enabled = True
        ww.process_audio = MagicMock(return_value=False)

        bi = MagicMock()
        bi.check = MagicMock(return_value=False)
        bi.start_monitoring = MagicMock()
        bi.stop_monitoring = MagicMock()

        dm = MagicMock()
        dm.process = MagicMock(return_value="Hello!")

        self.states = []
        self.pipeline = Pipeline(
            mic=mock_mic, wake_word=ww, barge_in=bi,
            stt=mock_stt, tts=mock_tts, dialog=dm,
            on_state_change=lambda s: self.states.append(s),
        )

    def test_initial_state(self):
        assert self.pipeline.state == PipelineState.SLEEPING

    def test_all_states_exist(self):
        assert PipelineState.SLEEPING.value == "sleeping"
        assert PipelineState.WAKE_DETECTED.value == "wake-detected"
        assert PipelineState.LISTENING.value == "listening"
        assert PipelineState.PROCESSING.value == "processing"
        assert PipelineState.SPEAKING.value == "speaking"
        assert PipelineState.ERROR.value == "error"

    def test_manual_wake_trigger(self):
        self.pipeline.trigger_wake()
        assert self.pipeline._wake_event.is_set()

    def test_follow_up_question(self):
        assert self.pipeline._should_follow_up("What can I help you with?") == True
        assert self.pipeline._should_follow_up("Would you like to try?") == True

    def test_follow_up_statement(self):
        assert self.pipeline._should_follow_up("Timer set for 5 minutes.") == False
        assert self.pipeline._should_follow_up("Opening Chrome.") == False
        assert self.pipeline._should_follow_up("Volume set to 50.") == False

    def test_status(self):
        status = self.pipeline.get_status()
        assert status["state"] == "sleeping"
        assert status["is_running"] == False
        assert "silence_threshold" in status

    def test_state_change_callback(self):
        self.pipeline._set_state(PipelineState.LISTENING)
        assert "listening" in self.states

    def test_stop_resets_to_sleeping(self):
        self.pipeline._set_state(PipelineState.PROCESSING)
        self.pipeline.stop()
        assert self.pipeline.state == PipelineState.SLEEPING
