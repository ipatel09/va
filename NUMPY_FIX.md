# NumPy 2.x Compatibility Fix

## Issue
If you see this error when running HIK:
```
UserWarning: Failed to initialize NumPy: _ARRAY_API not found
RuntimeError: Numpy is not available
```

This means you have NumPy 2.x installed, which is incompatible with PyTorch/Whisper.

## Solution

### Option 1: Reinstall from requirements.txt (Recommended)
```bash
source .venv/bin/activate  # or: source env/bin/activate
pip install -r requirements.txt --force-reinstall
```

### Option 2: Downgrade NumPy manually
```bash
source .venv/bin/activate  # or: source env/bin/activate
pip install "numpy>=1.24,<2.0" --force-reinstall --no-deps
```

### Verify the fix
```bash
python -c "import numpy; print(f'NumPy version: {numpy.__version__}')"
python -c "import whisper; print('Whisper OK')"
```

Expected output:
```
NumPy version: 1.26.4
Whisper OK
```

## Why this happens
NumPy 2.0 introduced breaking API changes. PyTorch and Whisper haven't been updated to support NumPy 2.x yet. The fix pins NumPy to 1.x until upstream packages add support.

## Permanent fix
The `requirements.txt` file now includes `numpy>=1.24,<2.0` to prevent this issue during fresh installations.
