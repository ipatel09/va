#!/bin/bash
# HIK — macOS Setup Script
# Creates virtual environment, installs dependencies, and sets up Electron.

set -e

echo ""
echo "🔧 HIK — macOS Setup"
echo "====================="
echo ""

# ─── Check Python ───
PYTHON=""
if command -v python3.11 &>/dev/null; then
    PYTHON="python3.11"
elif command -v python3 &>/dev/null; then
    PY_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
    PY_MAJOR=$(echo "$PY_VERSION" | cut -d. -f1)
    PY_MINOR=$(echo "$PY_VERSION" | cut -d. -f2)
    if [ "$PY_MAJOR" -ge 3 ] && [ "$PY_MINOR" -ge 10 ]; then
        PYTHON="python3"
    fi
fi

if [ -z "$PYTHON" ]; then
    echo "❌ Python 3.10+ is required but not found."
    echo "   Install with: brew install python@3.11"
    exit 1
fi

echo "✅ Python detected: $($PYTHON --version)"

# ─── Create Virtual Environment ───
if [ ! -d ".venv" ]; then
    echo "📦 Creating virtual environment..."
    $PYTHON -m venv .venv
else
    echo "✅ Virtual environment already exists"
fi

# Activate
source .venv/bin/activate
echo "✅ Virtual environment activated"

# ─── Upgrade pip ───
echo "📥 Upgrading pip..."
pip install --upgrade pip --quiet

# ─── Install Python dependencies ───
echo "📥 Installing Python dependencies..."
pip install -r requirements.txt --quiet 2>&1 | tail -5

echo "✅ Python dependencies installed"

# ─── Create runtime directories ───
echo "📁 Creating runtime directories..."
mkdir -p logs cache/tts chroma_data data models

# ─── Copy .env template ───
if [ ! -f "config/.env" ]; then
    cp config/.env.example config/.env
    echo "✅ Created config/.env from template"
else
    echo "✅ config/.env already exists"
fi

# ─── Setup Electron (if gui/frontend exists) ───
if [ -d "gui/frontend" ] && [ -f "gui/frontend/package.json" ]; then
    echo "📥 Installing Electron dependencies..."
    cd gui/frontend
    npm install --quiet 2>&1 | tail -3
    cd ../..
    echo "✅ Electron dependencies installed"
else
    echo "ℹ️  GUI frontend not yet created (will be set up in Phase 7)"
fi

# ─── Verify ───
echo ""
echo "✅ HIK setup complete!"
echo ""
echo "To run HIK:"
echo "  source .venv/bin/activate"
echo "  python main.py"
echo ""
