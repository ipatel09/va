"""
HIK — Audio utilities.
Chime generation, RMS calculation, WAV I/O, resampling, format conversion.
All chimes are synthesized via NumPy — no external audio files needed.
"""

import io
import wave
import struct
from typing import Optional, Tuple

import numpy as np

from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


# ─── RMS & Energy ───

def calculate_rms(audio_data: np.ndarray) -> float:
    """
    Calculate Root Mean Square (RMS) energy of audio data.

    Args:
        audio_data: Audio samples as numpy array.

    Returns:
        RMS energy value (0.0 to 1.0 for normalized audio).
    """
    if len(audio_data) == 0:
        return 0.0
    # Convert to float for calculation
    data = audio_data.astype(np.float64)
    return float(np.sqrt(np.mean(data ** 2)))


def calculate_rms_db(audio_data: np.ndarray) -> float:
    """
    Calculate RMS energy in decibels.

    Args:
        audio_data: Audio samples.

    Returns:
        RMS in dB (negative values, -inf for silence).
    """
    rms = calculate_rms(audio_data)
    if rms <= 0:
        return -100.0
    return float(20 * np.log10(rms))


# ─── Format Conversion ───

def int16_to_float32(audio_int16: np.ndarray) -> np.ndarray:
    """Convert int16 audio to float32 [-1.0, 1.0]."""
    return audio_int16.astype(np.float32) / 32768.0


def float32_to_int16(audio_float32: np.ndarray) -> np.ndarray:
    """Convert float32 audio [-1.0, 1.0] to int16."""
    clipped = np.clip(audio_float32, -1.0, 1.0)
    return (clipped * 32767).astype(np.int16)


# ─── Resampling ───

def resample(audio: np.ndarray, original_sr: int, target_sr: int) -> np.ndarray:
    """
    Resample audio to a different sample rate using linear interpolation.

    Args:
        audio: Audio samples.
        original_sr: Original sample rate.
        target_sr: Target sample rate.

    Returns:
        Resampled audio array.
    """
    if original_sr == target_sr:
        return audio

    duration = len(audio) / original_sr
    target_length = int(duration * target_sr)

    # Use numpy interpolation (no scipy dependency needed)
    x_original = np.linspace(0, duration, len(audio), endpoint=False)
    x_target = np.linspace(0, duration, target_length, endpoint=False)
    resampled = np.interp(x_target, x_original, audio.astype(np.float64))

    return resampled.astype(audio.dtype)


# ─── WAV I/O ───

def audio_to_wav_bytes(audio_data: np.ndarray, sample_rate: int, channels: int = 1) -> bytes:
    """
    Convert numpy audio array to WAV format bytes.

    Args:
        audio_data: Audio samples (int16).
        sample_rate: Sample rate in Hz.
        channels: Number of audio channels.

    Returns:
        WAV file content as bytes.
    """
    audio_int16 = audio_data.astype(np.int16) if audio_data.dtype != np.int16 else audio_data

    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(audio_int16.tobytes())

    return buf.getvalue()


def wav_bytes_to_audio(wav_bytes: bytes) -> Tuple[np.ndarray, int]:
    """
    Convert WAV bytes to numpy array.

    Args:
        wav_bytes: WAV file content.

    Returns:
        Tuple of (audio_data as int16 numpy array, sample_rate).
    """
    buf = io.BytesIO(wav_bytes)
    with wave.open(buf, 'rb') as wf:
        sample_rate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)
        audio = np.frombuffer(raw, dtype=np.int16)

    return audio, sample_rate


def save_wav(filepath: str, audio_data: np.ndarray, sample_rate: int, channels: int = 1):
    """Save numpy audio array to a WAV file."""
    audio_int16 = audio_data.astype(np.int16) if audio_data.dtype != np.int16 else audio_data

    with wave.open(filepath, 'wb') as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio_int16.tobytes())


def load_wav(filepath: str) -> Tuple[np.ndarray, int]:
    """Load a WAV file into a numpy array."""
    with wave.open(filepath, 'rb') as wf:
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
        audio = np.frombuffer(raw, dtype=np.int16)

    return audio, sample_rate


# ─── Chime Generation ───
# All chimes are synthesized via NumPy sine waves — no external files needed.

def _generate_tone(
    frequency: float,
    duration: float,
    sample_rate: int = 16000,
    amplitude: float = 0.3,
) -> np.ndarray:
    """Generate a pure sine wave tone."""
    t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
    tone = amplitude * np.sin(2 * np.pi * frequency * t)
    return tone


def _apply_envelope(audio: np.ndarray, attack: float = 0.02, release: float = 0.05) -> np.ndarray:
    """Apply attack/release envelope to avoid clicks."""
    length = len(audio)
    envelope = np.ones(length)

    # Attack (fade in)
    attack_samples = int(attack * length)
    if attack_samples > 0:
        envelope[:attack_samples] = np.linspace(0, 1, attack_samples)

    # Release (fade out)
    release_samples = int(release * length)
    if release_samples > 0:
        envelope[-release_samples:] = np.linspace(1, 0, release_samples)

    return audio * envelope


def generate_wake_chime(sample_rate: int = 16000) -> np.ndarray:
    """
    Generate wake-up chime — ascending two-tone (C5 → G5).
    Played when wake word is detected.

    Returns:
        Audio data as int16 numpy array.
    """
    tone1 = _generate_tone(523.25, 0.12, sample_rate, 0.25)  # C5
    tone2 = _generate_tone(783.99, 0.15, sample_rate, 0.25)  # G5
    gap = np.zeros(int(sample_rate * 0.03))  # 30ms gap

    chime = np.concatenate([tone1, gap, tone2])
    chime = _apply_envelope(chime)
    return float32_to_int16(chime)


def generate_error_chime(sample_rate: int = 16000) -> np.ndarray:
    """
    Generate error chime — descending two-tone (A4 → D4).
    Played when an error occurs.

    Returns:
        Audio data as int16 numpy array.
    """
    tone1 = _generate_tone(440.0, 0.15, sample_rate, 0.2)   # A4
    tone2 = _generate_tone(293.66, 0.2, sample_rate, 0.2)    # D4
    gap = np.zeros(int(sample_rate * 0.03))

    chime = np.concatenate([tone1, gap, tone2])
    chime = _apply_envelope(chime)
    return float32_to_int16(chime)


def generate_bye_chime(sample_rate: int = 16000) -> np.ndarray:
    """
    Generate goodbye chime — soft descending three-note (E5 → C5 → G4).
    Played when session ends.

    Returns:
        Audio data as int16 numpy array.
    """
    tone1 = _generate_tone(659.25, 0.1, sample_rate, 0.2)    # E5
    tone2 = _generate_tone(523.25, 0.1, sample_rate, 0.18)   # C5
    tone3 = _generate_tone(392.0, 0.15, sample_rate, 0.15)   # G4
    gap = np.zeros(int(sample_rate * 0.03))

    chime = np.concatenate([tone1, gap, tone2, gap, tone3])
    chime = _apply_envelope(chime)
    return float32_to_int16(chime)


def generate_processing_chime(sample_rate: int = 16000) -> np.ndarray:
    """
    Generate processing chime — single soft high tone.
    Indicates the assistant is thinking.

    Returns:
        Audio data as int16 numpy array.
    """
    tone = _generate_tone(880.0, 0.08, sample_rate, 0.15)  # A5
    tone = _apply_envelope(tone)
    return float32_to_int16(tone)


# ─── Playback ───

def play_audio(audio_data: np.ndarray, sample_rate: int = 16000, blocking: bool = True):
    """
    Play audio through the default output device.

    Args:
        audio_data: Audio samples (int16 or float32).
        sample_rate: Sample rate in Hz.
        blocking: If True, wait for playback to finish.
    """
    try:
        import sounddevice as sd

        # Convert to float32 for playback
        if audio_data.dtype == np.int16:
            play_data = int16_to_float32(audio_data)
        else:
            play_data = audio_data.astype(np.float32)

        sd.play(play_data, samplerate=sample_rate)
        if blocking:
            sd.wait()

    except ImportError:
        logger.warning("sounddevice not installed — cannot play audio")
    except Exception as e:
        logger.error(f"Audio playback failed: {e}")


def stop_playback():
    """Stop any currently playing audio."""
    try:
        import sounddevice as sd
        sd.stop()
    except ImportError:
        pass
    except Exception as e:
        logger.error(f"Stop playback failed: {e}")
