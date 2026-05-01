# 🎙️ HIK — Voice Assistant

> A cross-platform, offline-first voice assistant built with Python and Electron.  
> Zero API keys required — works entirely offline for core features.

![Python](https://img.shields.io/badge/Python-3.9+-blue?style=flat-square)
![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Windows-green?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)
![Tests](https://img.shields.io/badge/Tests-125%20passing-brightgreen?style=flat-square)

---

## ✨ Features

### 🗣️ Voice Pipeline
- **Wake Word** — "Hey HIK" detection via OpenWakeWord
- **Speech-to-Text** — Whisper → Vosk failover chain
- **Text-to-Speech** — Piper → gTTS → System TTS → Text-only (4-level fallback)
- **Barge-In** — Interrupt HIK mid-sentence by speaking
- **Follow-up** — Keeps listening after questions

### 🧠 Brain
- **9-Intent Classifier** — Regex-based, no ML overhead
- **25+ Response Patterns** — Time, date, jokes, math, greetings, and more
- **Conversation Context** — 10-message sliding window
- **Vector Memory** — ChromaDB for long-term semantic recall

### 🛠️ Skills (6 Built-in)

| Skill | Offline | Description |
|-------|---------|-------------|
| **System Control** | ✅ | Open/close apps, volume, brightness, screenshot, battery, lock, shutdown |
| **Calendar** | ✅ | Timers, reminders, events (SQLite-backed) |
| **Media Player** | ✅ | Play, pause, skip via OS media APIs |
| **Web Search** | ❌ | DuckDuckGo (free, no API key) |
| **News & Weather** | ❌ | Open-Meteo weather + DuckDuckGo news |
| **Translation** | ✅ | Argos Translate (16 languages) |

### 🖥️ GUI (Electron Overlay)
- **Glassmorphism** dark theme with animated orb
- **7 visual states** — Sleeping, Wake, Listening, Processing, Speaking, Error, Follow-up
- **Canvas waveform** visualizer during listening
- **System tray** with show/hide/quit menu
- **Global shortcut** — `Cmd+Shift+Space` to wake
- **Real-time chat** history (20 messages)
- **Settings panel** — sensitivity, TTS speed, network mode

---

## 🚀 Quick Start

### Prerequisites
- Python 3.9+
- Node.js 18+ (for Electron GUI)
- macOS or Windows

### Installation

```bash
# Clone the project
git clone https://github.com/Ishanhirani11/HIK-Voice_Based_Virtual_Assistant.git
cd HIK-Voice_Based_Virtual_Assistant

# Run setup script (creates venv, installs dependencies)
chmod +x scripts/setup.sh
./scripts/setup.sh

# Or manually:
python3 -m venv .venv
source .venv/bin/activate   # macOS/Linux
pip install -r requirements.txt

# Install Electron GUI
cd gui/frontend && npm install && cd ../..
```

### Running

```bash
# Activate virtual environment
source .venv/bin/activate

# Full mode (voice + GUI) - GUI launches automatically
python main.py

# Voice-only (no GUI)
python main.py --no-gui

# Text-only mode (type instead of speak)
python main.py --text

# Force offline mode
python main.py --offline

# Debug logging
python main.py --verbose
```

**Note:** When running in full mode, the Electron GUI will launch automatically. You no longer need to run the frontend separately.

### Text Mode Example
```
📝 HIK text mode — type your messages below.

You: hello
HIK: Hey there! What can I do for you?

You: what time is it
HIK: It's 10:30 PM.

You: set timer for 5 minutes
HIK: Timer set for 5 minutes.

You: weather in Mumbai
HIK: Weather in Mumbai, India: 28°C, partly cloudy. Wind speed: 12 km/h.

You: tell me a joke
HIK: Why do programmers prefer dark mode? Because light attracts bugs!

You: bye
HIK: Goodbye! Have a great day!
```

---

## 📁 Project Structure

```
HIK-Voice_Based_Virtual_Assistant/
├── main.py                    # Entry point & orchestrator
├── config/
│   ├── settings.yaml          # All configuration
│   ├── prompts.yaml           # System prompts & responses
│   └── .env.example           # Environment variables template
├── core/
│   ├── pipeline.py            # 6-state FSM
│   ├── audio/
│   │   ├── microphone.py      # Thread-safe mic capture
│   │   ├── wake_word.py       # OpenWakeWord detector
│   │   ├── barge_in.py        # RMS-based interrupt detection
│   │   └── audio_utils.py     # Chimes, RMS, format conversion
│   ├── stt/
│   │   ├── whisper_stt.py     # OpenAI Whisper engine
│   │   ├── vosk_stt.py        # Vosk offline engine
│   │   └── __init__.py        # STT manager with failover
│   ├── tts/
│   │   ├── piper_tts.py       # Piper ONNX engine
│   │   ├── gtts_tts.py        # Google Translate TTS
│   │   └── __init__.py        # TTS manager with cache
│   ├── brain/
│   │   ├── intent_classifier.py  # 9-intent regex classifier
│   │   ├── llm_client.py      # 25+ response patterns
│   │   ├── context.py         # Sliding-window context
│   │   ├── memory.py          # ChromaDB vector memory
│   │   └── dialog_manager.py  # Central conversation orchestrator
│   └── platform/
│       ├── mac.py             # macOS AppleScript APIs
│       └── windows.py         # Windows PowerShell APIs
├── skills/
│   ├── base_skill.py          # Abstract base with safe_execute()
│   ├── skill_loader.py        # Built-in + custom plugin loader
│   ├── system_control.py      # Apps, volume, brightness, etc.
│   ├── calendar_skill.py      # Timers, reminders, events
│   ├── media_player.py        # Play/pause/skip
│   ├── web_search.py          # DuckDuckGo
│   ├── news_weather.py        # Open-Meteo + DDG News
│   ├── translation.py         # Argos Translate
│   └── custom/                # Drop-in custom plugins
├── gui/
│   ├── bridge.py              # Python WebSocket server
│   └── frontend/
│       ├── main.js            # Electron main process
│       ├── preload.js         # Context bridge
│       ├── renderer.js        # 7-state UI + waveform
│       ├── index.html         # Overlay layout
│       └── styles.css         # Glassmorphism theme
├── utils/
│   ├── logger.py              # Rotating file + colored console
│   ├── helpers.py             # Config, paths, YAML
│   ├── cache.py               # LRU + persistent JSON
│   ├── network.py             # Online/offline monitor
│   ├── health.py              # RAM monitor + auto-unload
│   ├── secrets.py             # Keychain + .env
│   └── error_handler.py       # Custom exceptions + safe_execute
├── tests/                     # 125 unit tests
├── scripts/
│   ├── setup.sh               # macOS installer
│   ├── setup.bat              # Windows installer
│   ├── run.py                 # Dev launcher
│   ├── build.sh               # Production build
│   └── echo_test.py           # Audio hardware test
└── data/                      # SQLite databases, TTS cache
```

---

## ⚙️ Configuration

Edit `config/settings.yaml` to customize:

```yaml
audio:
  sample_rate: 16000           # Mic sample rate
  wake_word_sensitivity: 0.5   # 0.0–1.0
  silence_threshold: 300       # RMS threshold for silence
  silence_timeout_sec: 2.0     # Seconds of silence to stop

stt:
  primary_engine: whisper      # whisper or vosk
  whisper_model: small         # tiny, base, small, medium

tts:
  primary_engine: piper        # piper, gtts, or system
  tts_speed: 1.0              # Speech speed multiplier
  cache_max_mb: 500           # TTS disk cache limit

memory:
  context_window_size: 10      # Messages to keep in context
```

---

## 🔌 Custom Skills

Create a file in `skills/custom/` to add your own skill:

```python
from skills.base_skill import BaseSkill
from core.brain.intent_classifier import Intent

class MySkill(BaseSkill):
    SKILL_INTENT = Intent.GENERAL_CHAT

    def __init__(self):
        super().__init__(name="my_skill", offline_capable=True)

    def execute(self, intent_result):
        return "Hello from my custom skill!"
```

HIK will auto-discover and load it on startup.

---

## 🧪 Testing

```bash
# Run all 125 tests
python -m pytest tests/ -v

# Run specific test file
python -m pytest tests/unit/test_brain.py -v

# Audio hardware test
python scripts/echo_test.py
```

---

## 🏗️ Architecture

```
┌──────────┐    ┌───────────┐    ┌────────────┐    ┌──────────┐
│ Mic/Wake │───▶│  Pipeline │───▶│ STT → Brain│───▶│   TTS    │
│  Word    │    │   (FSM)   │    │  → Skills  │    │ (4-level)│
└──────────┘    └─────┬─────┘    └────────────┘    └──────────┘
                      │
                      ▼
                ┌───────────┐
                │ GUI Bridge│──── WebSocket ────▶ Electron
                └───────────┘
```

**Key Design Principles:**
- **Offline-first** — Core features work without internet
- **Zero API keys** — No cloud services required
- **Modular** — Every component is decoupled and replaceable
- **Thread-safe** — All components use proper synchronization
- **Lazy loading** — Models load on first use, unload when memory is high
- **Graceful degradation** — Failover chains for STT and TTS

---

## 📊 Stats

| Metric | Value |
|--------|-------|
| Python source files | 54 |
| Unit tests | 125 |
| Intents | 9 |
| Response patterns | 25+ |
| Skills | 6 built-in + custom |
| TTS fallback levels | 4 |
| Pipeline states | 6 |
| GUI orb animations | 7 |
| Supported languages | 16 (translation) |
| API keys required | 0 |

---

## 🔧 Troubleshooting

| Problem | Solution |
|---------|----------|
| Mic not detected | Run `python scripts/echo_test.py` to test hardware |
| Wake word not responding | Lower `wake_word_sensitivity` in settings.yaml |
| STT inaccurate | Try `whisper_model: base` for speed vs `small` for accuracy |
| TTS not speaking | Check `say "test"` (macOS) works in terminal |
| GUI not connecting | Ensure Python backend is running before Electron |
| High memory usage | Health monitor auto-unloads models above 3GB threshold |

---

## 📄 License

MIT License — built as a B.Tech capstone project.
