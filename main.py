#!/usr/bin/env python3
"""
HIK — Main Orchestrator
Entry point for the voice assistant.
Bootstraps all components, wires them together, and runs the pipeline.

Usage:
    python main.py                  # Full mode (GUI + voice)
    python main.py --no-gui         # Voice-only (no Electron)
    python main.py --offline        # Force offline mode
    python main.py --verbose        # Debug logging
    python main.py --text           # Text-only mode (type instead of speak)
"""

import sys
import signal
import argparse
import threading
import time

# ─── Project root on path ───
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

# ─── Fix macOS Python SSL certificate verification ───
# Python installed via python.org on macOS doesn't trust system CA certs.
# This sets certifi's CA bundle globally for urllib (used by argostranslate,
# openwakeword, etc.) and all SSL contexts.
import os
try:
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())
    import ssl
    ssl._create_default_https_context = lambda: ssl.create_default_context(
        cafile=certifi.where()
    )
except ImportError:
    pass  # certifi not installed — SSL may fail on macOS

from utils.logger import get_logger
from utils.helpers import get_config

# Suppress noisy third-party loggers
import logging
logging.getLogger("argostranslate").setLevel(logging.WARNING)
logging.getLogger("primp").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
from utils.network import NetworkMonitor
from utils.health import HealthMonitor
from utils.error_handler import install_global_exception_hook

logger = get_logger("main")


def parse_args():
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        prog="hik",
        description="HIK — Voice Assistant",
    )
    parser.add_argument("--no-gui", action="store_true",
                        help="Run without the Electron GUI")
    parser.add_argument("--offline", action="store_true",
                        help="Force offline mode")
    parser.add_argument("--verbose", action="store_true",
                        help="Enable debug logging")
    parser.add_argument("--text", action="store_true",
                        help="Text-only mode (type instead of speak)")
    return parser.parse_args()


class HIK:
    """
    Main application orchestrator.

    Initialization order:
    1. Config & utils (logger, error handler)
    2. Network & health monitors
    3. Brain (dialog manager + skills)
    4. Audio (microphone, wake word, barge-in)
    5. STT & TTS engines
    6. Pipeline FSM
    7. GUI bridge (optional)

    Shutdown order:
    1. Stop pipeline
    2. Stop audio
    3. Stop GUI bridge
    4. Stop monitors
    5. Flush logs & save memory
    """

    def __init__(self, args):
        self._args = args
        self._shutdown_event = threading.Event()

        # Components (initialized in start())
        self._network = None
        self._health = None
        self._dialog = None
        self._mic = None
        self._wake_word = None
        self._barge_in = None
        self._stt = None
        self._tts = None
        self._pipeline = None
        self._gui_bridge = None
        self._electron_process = None

    def start(self):
        """Initialize and start all components."""
        logger.info("=" * 50)
        logger.info(f"  HIK v{get_config('app.version', '1.0.0')} starting...")
        logger.info("=" * 50)

        # 1. Global error handler
        install_global_exception_hook()

        # 2. Network monitor
        self._network = NetworkMonitor()
        if self._args.offline:
            self._network.set_mode("offline")
            logger.info("Forced OFFLINE mode")
        else:
            self._network.start()

        # 3. Health monitor
        self._health = HealthMonitor()
        self._health.start()

        # 4. Brain (dialog + skills)
        self._init_brain()

        if self._args.text:
            # Text-only mode — skip audio
            self._run_text_mode()
            return

        # 5. Audio components
        self._init_audio()

        # 6. STT & TTS
        self._init_stt_tts()

        # 7. Pipeline
        self._init_pipeline()

        # 8. GUI (optional)
        if not self._args.no_gui:
            self._init_gui()

        # 9. Start pipeline
        self._mic.start()
        self._pipeline.start()

        logger.info("")
        logger.info("🎤 HIK is running! Say 'Hey Jarvis' to wake.")
        logger.info("   Press Ctrl+C to quit.")
        logger.info("")

        # Wait for shutdown
        self._wait_for_shutdown()

    def _init_brain(self):
        """Initialize dialog manager and register skills."""
        from core.brain.dialog_manager import DialogManager
        from skills.skill_loader import load_all_skills

        self._dialog = DialogManager()
        self._dialog.set_online(self._network.is_online if self._network else True)

        # Register skills
        skills = load_all_skills()
        for intent, skill in skills.items():
            self._dialog.register_skill(intent, skill.safe_execute)

        # Listen for network changes
        if self._network:
            self._network.on_change(
                lambda online: self._dialog.set_online(online)
            )

        logger.info(f"Brain ready — {len(skills)} skills registered")

    def _init_audio(self):
        """Initialize microphone, wake word, and barge-in."""
        from core.audio.microphone import Microphone
        from core.audio.wake_word import WakeWordDetector
        from core.audio.barge_in import BargeInDetector

        self._mic = Microphone()
        self._wake_word = WakeWordDetector()
        self._barge_in = BargeInDetector()

        logger.info("Audio components ready")

    def _init_stt_tts(self):
        """Initialize STT and TTS managers."""
        from core.stt import STTManager
        from core.tts import TTSManager

        self._stt = STTManager()
        self._tts = TTSManager()

        # Register for health monitor unloading
        if self._health:
            self._health.register_unload_callback(self._stt.unload_all)

        logger.info("STT/TTS ready")

    def _init_pipeline(self):
        """Initialize the audio pipeline FSM."""
        from core.pipeline import Pipeline

        def on_state_change(state):
            if self._gui_bridge:
                self._gui_bridge.send_state(state)

        def on_user_text(text):
            if self._gui_bridge:
                self._gui_bridge.send_response(text, is_user=True)

        def on_response_text(text):
            if self._gui_bridge:
                self._gui_bridge.send_response(text, is_user=False)

        self._pipeline = Pipeline(
            mic=self._mic,
            wake_word=self._wake_word,
            barge_in=self._barge_in,
            stt=self._stt,
            tts=self._tts,
            dialog=self._dialog,
            on_state_change=on_state_change,
            on_user_text=on_user_text,
            on_response_text=on_response_text,
        )

        logger.info("Pipeline ready")

    def _init_gui(self):
        """Initialize the WebSocket GUI bridge and launch Electron."""
        try:
            from gui.bridge import GUIBridge
            import subprocess

            self._gui_bridge = GUIBridge()

            # Handle GUI events
            self._gui_bridge.on_message("wake_trigger", lambda d: self._pipeline.trigger_wake())
            self._gui_bridge.on_message("settings_change", self._handle_settings_change)

            self._gui_bridge.start()
            logger.info("GUI bridge ready")

            # Launch Electron GUI
            gui_dir = Path(__file__).parent / "gui" / "frontend"
            if not (gui_dir / "node_modules").exists():
                logger.warning("Electron dependencies not installed. Run: cd gui/frontend && npm install")
            else:
                try:
                    self._electron_process = subprocess.Popen(
                        ["npm", "start"],
                        cwd=str(gui_dir),
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    logger.info("Electron GUI launched")
                except Exception as e:
                    logger.warning(f"Failed to launch Electron: {e}")
                    self._electron_process = None

        except Exception as e:
            logger.warning(f"GUI bridge failed to start: {e}")
            self._gui_bridge = None

    def _handle_settings_change(self, data):
        """Handle settings changes from the GUI."""
        if "sensitivity" in data:
            self._wake_word.set_sensitivity(data["sensitivity"])
        if "network_mode" in data:
            if self._network:
                self._network.set_mode(data["network_mode"])
        if "tts_speed" in data:
            if self._tts:
                try:
                    self._tts.set_speed(float(data["tts_speed"]))
                except (ValueError, AttributeError):
                    pass
        logger.debug(f"Settings updated: {data}")

    def _run_text_mode(self):
        """Text-only interactive mode (no audio)."""
        logger.info("")
        logger.info("📝 HIK text mode — type your messages below.")
        logger.info("   Type 'quit' or 'exit' to stop.")
        logger.info("")

        try:
            while not self._shutdown_event.is_set():
                try:
                    user_input = input("You: ").strip()
                except EOFError:
                    break

                if not user_input:
                    continue

                if user_input.lower() in ("quit", "exit"):
                    break

                response = self._dialog.process(user_input)
                print(f"HIK: {response}")
                print()

                # Check for BYE via dialog's classified intent
                intent_result = self._dialog.last_intent_result
                if intent_result:
                    from core.brain.intent_classifier import Intent
                    if intent_result.intent == Intent.BYE:
                        break

        except KeyboardInterrupt:
            pass

        self.shutdown()

    def _wait_for_shutdown(self):
        """Wait for shutdown signal."""
        try:
            while not self._shutdown_event.is_set():
                self._shutdown_event.wait(timeout=1)
        except KeyboardInterrupt:
            logger.info("Ctrl+C received")

        self.shutdown()

    def shutdown(self):
        """Graceful shutdown sequence."""
        if self._shutdown_event.is_set():
            return
        self._shutdown_event.set()

        logger.info("")
        logger.info("Shutting down HIK...")

        # 1. Stop pipeline
        if self._pipeline:
            self._pipeline.stop()

        # 2. Stop audio
        if self._mic:
            self._mic.stop()

        # 3. Stop GUI
        if self._gui_bridge:
            self._gui_bridge.stop()
        
        # 4. Terminate Electron process
        if self._electron_process:
            try:
                self._electron_process.terminate()
                self._electron_process.wait(timeout=3)
            except Exception:
                self._electron_process.kill()

        # 5. Stop monitors
        if self._network:
            self._network.stop()
        if self._health:
            self._health.stop()

        # 6. Cleanup brain
        if self._dialog:
            self._dialog.cleanup()

        # 7. Unload models
        if self._stt:
            self._stt.unload_all()
        if self._tts:
            self._tts.unload_all()

        logger.info("HIK shutdown complete. Goodbye! 👋")


def main():
    args = parse_args()

    # Setup signal handlers
    app = HIK(args)

    def signal_handler(sig, frame):
        logger.info(f"Signal {sig} received")
        app.shutdown()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Start
    app.start()


if __name__ == "__main__":
    main()
