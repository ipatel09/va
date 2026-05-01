# Changes Summary

## Auto-Launch Electron GUI from main.py

### Problem
Previously, users had to run two separate commands to start HIK:
1. `python main.py` - Start the Python backend
2. `cd gui/frontend && npm start` - Start the Electron GUI

This was inconvenient and error-prone.

### Solution
Modified `main.py` to automatically launch the Electron GUI as a subprocess when running in full mode (default).

---

## Fixed NumPy 2.x Compatibility Issue

### Problem
NumPy 2.x introduced breaking changes that cause PyTorch and Whisper to fail with:
```
UserWarning: Failed to initialize NumPy: _ARRAY_API not found
RuntimeError: Numpy is not available
```

This prevented Whisper STT from loading, causing the system to fall back to Vosk.

### Solution
Pinned NumPy to version `>=1.24,<2.0` in `requirements.txt` to maintain compatibility with PyTorch/Whisper.

### Changes Made
- Updated `requirements.txt`: Changed `numpy>=1.24` to `numpy>=1.24,<2.0`
- Added comment explaining the version constraint

### Verification
```bash
pip install "numpy>=1.24,<2.0" --force-reinstall --no-deps
python -c "import whisper; whisper.load_model('tiny')"
```

---

### Changes Made

#### 1. `main.py`
- Added `_electron_process` attribute to `HIK.__init__()` to track the Electron subprocess
- Modified `_init_gui()` method to:
  - Import `subprocess` module
  - Check if `node_modules` exists in `gui/frontend/`
  - Launch Electron using `subprocess.Popen(["npm", "start"], cwd=gui_dir)`
  - Suppress stdout/stderr to keep console clean
  - Store process reference for cleanup
- Modified `shutdown()` method to:
  - Gracefully terminate the Electron process
  - Wait up to 3 seconds for clean shutdown
  - Force kill if necessary

#### 2. `README.md`
- Updated "Running" section to clarify GUI launches automatically
- Added note: "When running in full mode, the Electron GUI will launch automatically. You no longer need to run the frontend separately."

### Usage

Now users only need to run:
```bash
python main.py
```

The Electron GUI will launch automatically and connect to the WebSocket backend.

### Modes

- **Full mode** (default): `python main.py` - Launches both backend and GUI
- **Voice-only**: `python main.py --no-gui` - Backend only, no GUI
- **Text-only**: `python main.py --text` - Interactive text mode, no audio or GUI
- **Offline**: `python main.py --offline` - Force offline mode

### Technical Details

- Electron process runs as a child process of the Python backend
- Process is terminated gracefully on shutdown (SIGTERM → SIGKILL fallback)
- If `node_modules` is missing, a warning is logged but the backend continues
- If Electron fails to launch, a warning is logged but the backend continues
- WebSocket connection remains the same (ws://127.0.0.1:8765)

### Testing

To test the changes:
1. Ensure dependencies are installed: `cd gui/frontend && npm install`
2. Run: `python main.py`
3. Verify:
   - Python backend starts
   - Electron GUI window appears
   - WebSocket connection is established
   - GUI shows "Connected" status
4. Test shutdown: Press Ctrl+C
5. Verify:
   - Python backend shuts down gracefully
   - Electron window closes
   - No orphaned processes remain

### Backward Compatibility

The changes are fully backward compatible:
- `--no-gui` flag still works as before
- Manual GUI launch still works if needed
- All existing functionality preserved
