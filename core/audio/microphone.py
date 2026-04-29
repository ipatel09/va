"""
HIK — Thread-safe microphone capture.
Captures audio from the default input device using sounddevice.
Produces 16kHz mono int16 chunks via a thread-safe queue.
"""

import queue
import threading
from typing import Optional, Callable

import numpy as np

from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


class Microphone:
    """
    Thread-safe microphone capture using sounddevice.

    Features:
    - Continuous audio capture in a background callback
    - 16kHz, mono, int16 format
    - Thread-safe queue for consumer access
    - Configurable chunk size and device selection
    - Start/stop lifecycle with resource cleanup
    """

    def __init__(self):
        self._sample_rate = get_config("audio.sample_rate", 16000)
        self._channels = get_config("audio.channels", 1)
        self._chunk_size = get_config("audio.chunk_size", 1024)

        self._stream = None
        self._audio_queue = queue.Queue(maxsize=100)
        self._is_running = False
        self._lock = threading.Lock()
        self._on_audio_callback = None  # Optional: real-time callback for each chunk

        logger.info(
            f"Microphone initialized — rate={self._sample_rate}Hz, "
            f"channels={self._channels}, chunk={self._chunk_size}"
        )

    @property
    def sample_rate(self) -> int:
        """Audio sample rate in Hz."""
        return self._sample_rate

    @property
    def chunk_size(self) -> int:
        """Audio chunk size in samples."""
        return self._chunk_size

    @property
    def is_running(self) -> bool:
        """Whether the microphone is currently capturing."""
        return self._is_running

    @property
    def audio_queue(self) -> queue.Queue:
        """Thread-safe queue of audio chunks (np.ndarray int16)."""
        return self._audio_queue

    def set_audio_callback(self, callback: Callable[[np.ndarray], None]) -> None:
        """
        Set a real-time callback for each audio chunk.
        Called in the audio thread — keep it fast!

        Args:
            callback: Function receiving each audio chunk as np.ndarray.
        """
        self._on_audio_callback = callback

    def start(self) -> bool:
        """
        Start microphone capture.

        Returns:
            True if started successfully.
        """
        with self._lock:
            if self._is_running:
                logger.warning("Microphone already running")
                return True

            try:
                import sounddevice as sd

                # Query default device to verify it exists
                device_info = sd.query_devices(kind='input')
                logger.info(f"Using input device: {device_info['name']}")

                self._stream = sd.InputStream(
                    samplerate=self._sample_rate,
                    channels=self._channels,
                    dtype='int16',
                    blocksize=self._chunk_size,
                    callback=self._audio_callback,
                )
                self._stream.start()
                self._is_running = True
                logger.info("Microphone capture started")
                return True

            except ImportError:
                logger.error("sounddevice not installed — pip install sounddevice")
                return False
            except Exception as e:
                logger.error(f"Microphone start failed: {e}")
                return False

    def stop(self):
        """Stop microphone capture and release resources."""
        with self._lock:
            if not self._is_running:
                return

            try:
                if self._stream:
                    self._stream.stop()
                    self._stream.close()
                    self._stream = None
            except Exception as e:
                logger.error(f"Microphone stop error: {e}")
            finally:
                self._is_running = False
                self._clear_queue()
                logger.info("Microphone capture stopped")

    def read_chunk(self, timeout: float = 1.0) -> Optional[np.ndarray]:
        """
        Read one audio chunk from the queue (blocking).

        Args:
            timeout: Max seconds to wait for data.

        Returns:
            Audio chunk as int16 numpy array, or None on timeout.
        """
        try:
            return self._audio_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def read_all_available(self) -> list:
        """
        Read all currently queued audio chunks (non-blocking).

        Returns:
            List of audio chunks.
        """
        chunks = []
        while not self._audio_queue.empty():
            try:
                chunks.append(self._audio_queue.get_nowait())
            except queue.Empty:
                break
        return chunks

    def flush(self):
        """Discard all buffered audio data."""
        self._clear_queue()

    def _audio_callback(self, indata, frames, time_info, status):
        """
        Sounddevice callback — called from the audio thread.
        Puts audio chunks into the queue.
        """
        if status:
            logger.debug(f"Audio status: {status}")

        # Copy the data (sounddevice reuses the buffer)
        chunk = indata[:, 0].copy() if indata.ndim > 1 else indata.copy().flatten()

        # Put into queue (non-blocking, drop if full)
        try:
            self._audio_queue.put_nowait(chunk)
        except queue.Full:
            # Drop oldest chunk to prevent backup
            try:
                self._audio_queue.get_nowait()
                self._audio_queue.put_nowait(chunk)
            except queue.Empty:
                pass

        # Real-time callback (for wake word, VAD, etc.)
        if self._on_audio_callback:
            try:
                self._on_audio_callback(chunk)
            except Exception as e:
                logger.debug(f"Audio callback error: {e}")

    def _clear_queue(self):
        """Empty the audio queue."""
        while not self._audio_queue.empty():
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                break

    def get_status(self) -> dict:
        """Get current microphone status."""
        return {
            "is_running": self._is_running,
            "sample_rate": self._sample_rate,
            "channels": self._channels,
            "chunk_size": self._chunk_size,
            "queue_size": self._audio_queue.qsize(),
        }
