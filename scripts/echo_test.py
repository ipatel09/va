#!/usr/bin/env python3
"""
HIK — Echo Test (Audio Diagnostic)
Captures 3 seconds of mic audio, prints RMS levels, and plays it back.
Use this to verify your microphone and speakers are working.

Usage:
    python scripts/echo_test.py
"""

import sys
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np


def main():
    try:
        import sounddevice as sd
    except ImportError:
        print("❌ sounddevice not installed!")
        print("   Run: pip install sounddevice")
        return

    from core.audio.audio_utils import (
        calculate_rms,
        generate_wake_chime,
        generate_error_chime,
        generate_bye_chime,
        play_audio,
        int16_to_float32,
    )

    sample_rate = 16000
    duration = 3  # seconds

    print("")
    print("🎤 HIK — Echo Test")
    print("=" * 40)
    print("")

    # 1. Test chimes
    print("🔔 Playing wake chime...")
    wake_chime = generate_wake_chime(sample_rate)
    play_audio(wake_chime, sample_rate, blocking=True)
    time.sleep(0.3)

    print("🔔 Playing error chime...")
    error_chime = generate_error_chime(sample_rate)
    play_audio(error_chime, sample_rate, blocking=True)
    time.sleep(0.3)

    print("🔔 Playing bye chime...")
    bye_chime = generate_bye_chime(sample_rate)
    play_audio(bye_chime, sample_rate, blocking=True)
    time.sleep(0.5)

    # 2. List audio devices
    print("")
    print("📋 Audio Devices:")
    print("-" * 40)
    try:
        devices = sd.query_devices()
        default_in = sd.default.device[0]
        default_out = sd.default.device[1]
        for i, d in enumerate(devices):
            marker = ""
            if i == default_in:
                marker += " ◀ INPUT"
            if i == default_out:
                marker += " ◀ OUTPUT"
            if d['max_input_channels'] > 0 or d['max_output_channels'] > 0:
                print(f"  [{i}] {d['name']} (in={d['max_input_channels']}, out={d['max_output_channels']}){marker}")
    except Exception as e:
        print(f"  Error listing devices: {e}")

    # 3. Record audio
    print("")
    print(f"🎙️  Recording {duration} seconds... Speak now!")
    print("")

    try:
        audio = sd.rec(
            int(duration * sample_rate),
            samplerate=sample_rate,
            channels=1,
            dtype='int16',
        )
        
        # Show RMS levels while recording
        for i in range(duration):
            time.sleep(1)
            # Calculate RMS of recorded portion so far
            recorded = audio[:int((i + 1) * sample_rate), 0]
            rms = calculate_rms(recorded)
            bar_len = int(min(rms / 100, 30))
            bar = "█" * bar_len + "░" * (30 - bar_len)
            print(f"  [{i+1}s] RMS: {rms:>8.1f}  |{bar}|")

        sd.wait()  # Wait for recording to finish

    except Exception as e:
        print(f"❌ Recording failed: {e}")
        return

    # Flatten to 1D
    audio_flat = audio[:, 0] if audio.ndim > 1 else audio.flatten()

    # 4. Stats
    rms_total = calculate_rms(audio_flat)
    peak = np.max(np.abs(audio_flat.astype(np.float64)))
    print("")
    print(f"📊 Recording Stats:")
    print(f"   Samples:  {len(audio_flat)}")
    print(f"   Duration: {len(audio_flat) / sample_rate:.2f}s")
    print(f"   RMS:      {rms_total:.1f}")
    print(f"   Peak:     {peak:.0f} / 32767")
    print(f"   Format:   {audio_flat.dtype}, {sample_rate}Hz, mono")

    if rms_total < 50:
        print("")
        print("⚠️  Very low audio level — check your microphone!")
    elif rms_total > 5000:
        print("")
        print("⚠️  Very high audio level — your mic may be too sensitive")

    # 5. Playback
    print("")
    print("🔊 Playing back recording...")
    play_audio(audio_flat, sample_rate, blocking=True)

    # 6. Done
    print("")
    print("✅ Echo test complete!")
    print("")

    if rms_total > 50:
        print("🎉 Your audio setup is working correctly.")
    else:
        print("⚠️  Audio levels were very low. Troubleshooting:")
        print("   1. Check microphone permissions in System Preferences")
        print("   2. Ensure no other app is using the microphone")
        print("   3. Try a different input device")
    print("")


if __name__ == "__main__":
    main()
