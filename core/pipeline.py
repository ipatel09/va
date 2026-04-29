"""
HIK — Audio Pipeline State Machine.
6 states: SLEEPING → WAKE_DETECTED → LISTENING → PROCESSING → SPEAKING → ERROR
Orchestrates microphone → STT → brain → TTS → GUI flow.
"""

import time
import threading
import numpy as np
from enum import Enum
from typing import Optional, Callable

from core.audio.microphone import Microphone
from core.audio.wake_word import WakeWordDetector
from core.audio.barge_in import BargeInDetector
from core.audio.audio_utils import (
    generate_wake_chime, generate_error_chime, generate_bye_chime,
    play_audio, stop_playback, calculate_rms,
)
from core.stt import STTManager
from core.tts import TTSManager
from core.brain.dialog_manager import DialogManager
from core.brain.intent_classifier import Intent
from utils.logger import get_logger
from utils.helpers import get_config
from utils.error_handler import STTError, TTSError, safe_execute

logger = get_logger(__name__)


class PipelineState(Enum):
    SLEEPING = "sleeping"
    WAKE_DETECTED = "wake-detected"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"
    ERROR = "error"


class Pipeline:
    """
    Audio pipeline FSM — central conversation loop.

    Flow:
    1. SLEEPING: Mic feeds chunks to wake word detector
    2. WAKE_DETECTED: Play chime, flush audio buffer
    3. LISTENING: Record audio until silence timeout
    4. PROCESSING: STT → Brain → get response
    5. SPEAKING: TTS plays response (barge-in monitored)
    6. Follow-up check → back to LISTENING or SLEEPING

    Features:
    - Energy-based silence detection with configurable timeout
    - Follow-up heuristic (questions → keep listening)
    - Barge-in detection during SPEAKING
    - GUI state sync via callback
    - Manual wake trigger (keyboard/GUI)
    - Thread-safe state transitions
    - Graceful error recovery
    """

    def __init__(
        self,
        mic: Microphone,
        wake_word: WakeWordDetector,
        barge_in: BargeInDetector,
        stt: STTManager,
        tts: TTSManager,
        dialog: DialogManager,
        on_state_change: Optional[Callable] = None,
        on_user_text: Optional[Callable] = None,
        on_response_text: Optional[Callable] = None,
    ):
        self._mic = mic
        self._wake_word = wake_word
        self._barge_in = barge_in
        self._stt = stt
        self._tts = tts
        self._dialog = dialog

        # Callbacks
        self._on_state_change = on_state_change
        self._on_user_text = on_user_text
        self._on_response_text = on_response_text

        # Config
        self._silence_threshold = get_config("audio.silence_threshold", 300)
        self._silence_timeout = get_config("audio.silence_timeout_sec", 2.0)
        self._max_listen_sec = get_config("audio.max_listen_sec", 15)
        self._follow_up_timeout = get_config("audio.follow_up_timeout_sec", 4.0)

        # State
        self._state = PipelineState.SLEEPING
        self._running = False
        self._recorded_audio = None  # Set in _do_listening()
        self._thread = None
        self._lock = threading.Lock()
        self._wake_event = threading.Event()

        logger.info("Pipeline initialized")

    @property
    def state(self) -> PipelineState:
        """Current pipeline state."""
        return self._state

    @property
    def is_running(self) -> bool:
        """Whether the pipeline loop is running."""
        return self._running

    def start(self):
        """Start the pipeline loop in a background thread."""
        if self._running:
            logger.warning("Pipeline already running")
            return

        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info("Pipeline started")

    def stop(self):
        """Stop the pipeline loop."""
        self._running = False
        self._wake_event.set()  # Unblock any wait
        if self._thread:
            self._thread.join(timeout=5)
        self._set_state(PipelineState.SLEEPING)
        logger.info("Pipeline stopped")

    def trigger_wake(self):
        """Manually trigger wake (from keyboard shortcut or GUI click)."""
        logger.info("Manual wake trigger")
        self._wake_event.set()

    def _set_state(self, new_state: PipelineState):
        """Set pipeline state and notify listeners."""
        old = self._state
        self._state = new_state
        if old != new_state:
            logger.info(f"Pipeline: {old.value} → {new_state.value}")
            if self._on_state_change:
                try:
                    self._on_state_change(new_state.value)
                except Exception as e:
                    logger.debug(f"State change callback error: {e}")

    def _run_loop(self):
        """Main pipeline loop."""
        logger.info("Pipeline loop started")

        while self._running:
            try:
                if self._state == PipelineState.SLEEPING:
                    self._do_sleeping()
                elif self._state == PipelineState.WAKE_DETECTED:
                    self._do_wake_detected()
                elif self._state == PipelineState.LISTENING:
                    self._do_listening()
                elif self._state == PipelineState.PROCESSING:
                    self._do_processing()
                elif self._state == PipelineState.SPEAKING:
                    # Speaking is handled in _do_processing
                    self._set_state(PipelineState.SLEEPING)
                elif self._state == PipelineState.ERROR:
                    self._do_error()
            except Exception as e:
                logger.error(f"Pipeline loop error: {e}")
                self._set_state(PipelineState.ERROR)

        logger.info("Pipeline loop ended")

    # ─── State Handlers ───

    def _do_sleeping(self):
        """
        SLEEPING: Feed mic chunks to wake word detector.
        Also checks for manual wake trigger.
        """
        self._set_state(PipelineState.SLEEPING)

        while self._running and self._state == PipelineState.SLEEPING:
            # Check manual wake
            if self._wake_event.is_set():
                self._wake_event.clear()
                self._set_state(PipelineState.WAKE_DETECTED)
                return

            # Read mic chunk for wake word
            chunk = self._mic.read_chunk(timeout=0.5)
            if chunk is not None and self._wake_word.enabled:
                detected = self._wake_word.process_audio(chunk)
                if detected:
                    self._set_state(PipelineState.WAKE_DETECTED)
                    return

    def _do_wake_detected(self):
        """
        WAKE_DETECTED: Play chime, flush audio buffer, transition to LISTENING.
        """
        self._set_state(PipelineState.WAKE_DETECTED)

        # Play wake chime
        try:
            chime = generate_wake_chime()
            play_audio(chime, 16000, blocking=True)
        except Exception as e:
            logger.debug(f"Wake chime failed: {e}")

        # Flush mic buffer (discard audio during chime)
        self._mic.flush()
        time.sleep(0.1)

        self._set_state(PipelineState.LISTENING)

    def _do_listening(self):
        """
        LISTENING: Record audio until silence timeout or max duration.
        Collects audio chunks until user stops speaking.
        """
        self._set_state(PipelineState.LISTENING)

        audio_chunks = []
        silence_start = None
        listen_start = time.time()

        while self._running and self._state == PipelineState.LISTENING:
            chunk = self._mic.read_chunk(timeout=0.5)
            if chunk is None:
                continue

            audio_chunks.append(chunk)
            rms = calculate_rms(chunk)

            # Check if user is speaking
            if rms > self._silence_threshold:
                silence_start = None  # Reset silence timer
            else:
                if silence_start is None:
                    silence_start = time.time()
                elif time.time() - silence_start > self._silence_timeout:
                    # Silence timeout → done listening
                    logger.info("Silence detected — done listening")
                    break

            # Max listen duration guard
            if time.time() - listen_start > self._max_listen_sec:
                logger.info("Max listen duration reached")
                break

        # Combine audio
        if audio_chunks:
            self._recorded_audio = np.concatenate(audio_chunks)
            logger.info(f"Recorded {len(self._recorded_audio)} samples "
                        f"({len(self._recorded_audio) / 16000:.1f}s)")
            self._set_state(PipelineState.PROCESSING)
        else:
            logger.warning("No audio recorded")
            self._set_state(PipelineState.SLEEPING)

    def _do_processing(self):
        """
        PROCESSING: STT → Brain → TTS → follow-up check.
        """
        self._set_state(PipelineState.PROCESSING)

        try:
            # 1. STT
            user_text = self._stt.transcribe(self._recorded_audio, 16000)
            logger.info(f"User said: '{user_text}'")

            # Notify callback
            if self._on_user_text:
                self._on_user_text(user_text)

            # 2. Brain
            response = self._dialog.process(user_text)
            logger.info(f"Response: '{response[:80]}'")

            # Notify callback
            if self._on_response_text:
                self._on_response_text(response)

            # 3. Check for BYE intent (use dialog's already-classified result)
            last_intent = None
            intent_result = self._dialog.last_intent_result
            if intent_result:
                last_intent = intent_result.intent

            if last_intent == Intent.BYE:
                # Play goodbye chime
                self._set_state(PipelineState.SPEAKING)
                try:
                    self._tts.speak(response)
                    bye_chime = generate_bye_chime()
                    play_audio(bye_chime, 16000, blocking=True)
                except Exception as e:
                    logger.error(f"Bye TTS failed: {e}")
                self._set_state(PipelineState.SLEEPING)
                return

            # 4. TTS (speak response)
            self._set_state(PipelineState.SPEAKING)

            # Start barge-in monitoring
            self._barge_in.start_monitoring()
            self._mic.set_audio_callback(self._check_barge_in)

            try:
                self._tts.speak(response)
            except Exception as e:
                logger.error(f"TTS failed: {e}")
            finally:
                self._barge_in.stop_monitoring()
                self._mic.set_audio_callback(None)

            # 5. Follow-up check
            if self._should_follow_up(response):
                logger.info("Follow-up expected — listening again")
                self._mic.flush()
                self._set_state(PipelineState.LISTENING)
            else:
                self._set_state(PipelineState.SLEEPING)

        except STTError as e:
            logger.error(f"STT failed: {e}")
            self._handle_error("I didn't catch that. Could you say it again?")
        except Exception as e:
            logger.error(f"Processing failed: {e}")
            self._handle_error("Something went wrong. Please try again.")

    def _do_error(self):
        """ERROR: Play error chime and recover to SLEEPING."""
        try:
            chime = generate_error_chime()
            play_audio(chime, 16000, blocking=True)
        except Exception:
            pass

        time.sleep(1)
        self._set_state(PipelineState.SLEEPING)

    # ─── Helpers ───

    def _handle_error(self, message: str):
        """Handle error — speak message, play chime, return to sleep."""
        self._set_state(PipelineState.ERROR)
        if self._on_response_text:
            self._on_response_text(message)
        try:
            self._tts.speak(message)
        except Exception:
            pass
        self._set_state(PipelineState.SLEEPING)

    def _check_barge_in(self, audio_chunk: np.ndarray):
        """Barge-in callback — called for each mic chunk during TTS."""
        if self._barge_in.check(audio_chunk):
            logger.info("Barge-in detected — interrupting TTS")
            self._tts.stop()
            self._barge_in.stop_monitoring()
            self._mic.set_audio_callback(None)
            self._mic.flush()
            self._set_state(PipelineState.LISTENING)

    def _should_follow_up(self, response: str) -> bool:
        """Heuristic: should we keep listening for a follow-up?"""
        follow_up_markers = [
            "?",
            "anything else",
            "what else",
            "how can i help",
            "need anything",
            "would you like",
            "do you want",
            "shall i",
            "try saying",
        ]
        lower = response.lower()
        return any(marker in lower for marker in follow_up_markers)

    def get_status(self) -> dict:
        """Get pipeline status."""
        return {
            "state": self._state.value,
            "is_running": self._running,
            "silence_threshold": self._silence_threshold,
            "silence_timeout": self._silence_timeout,
        }
