#!/bin/bash
# HIK — Build script
# Packages Python backend with PyInstaller and Electron frontend.

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
BUILD_DIR="$PROJECT_ROOT/dist"

echo "═══════════════════════════════════════"
echo "  HIK Build Script"
echo "═══════════════════════════════════════"
echo ""

# 1. Python compile check
echo "🔍 Checking Python syntax..."
find "$PROJECT_ROOT" -name "*.py" -not -path "*/node_modules/*" -not -path "*/.venv/*" -not -path "*/dist/*" | while read f; do
    python3 -m py_compile "$f" || { echo "❌ Syntax error in $f"; exit 1; }
done
echo "✅ All Python files compile"

# 2. Run tests
echo ""
echo "🧪 Running tests..."
cd "$PROJECT_ROOT"
python3 -m pytest tests/ -v --tb=short || { echo "❌ Tests failed"; exit 1; }
echo "✅ All tests pass"

# 3. PyInstaller (optional — only if installed)
if command -v pyinstaller &> /dev/null; then
    echo ""
    echo "📦 Building Python backend with PyInstaller..."
    pyinstaller --onefile --name hik-backend \
        --add-data "config:config" \
        --hidden-import=sounddevice \
        --hidden-import=numpy \
        main.py
    echo "✅ Backend built: dist/hik-backend"
else
    echo ""
    echo "⚠️  PyInstaller not found — skipping backend packaging"
    echo "   Install with: pip install pyinstaller"
fi

# 4. Electron packaging (optional — only if electron-packager installed)
if [ -d "$PROJECT_ROOT/gui/frontend/node_modules" ]; then
    echo ""
    echo "📦 Packaging Electron frontend..."
    cd "$PROJECT_ROOT/gui/frontend"

    if npx electron-packager --help &> /dev/null 2>&1; then
        npx electron-packager . HIK --platform=darwin --arch=x64 --out="$BUILD_DIR" --overwrite
        echo "✅ Electron app built: dist/HIK-darwin-x64/"
    else
        echo "⚠️  electron-packager not found — skipping GUI packaging"
        echo "   Install with: npm install electron-packager --save-dev"
    fi
else
    echo "⚠️  Node modules not installed — skipping Electron build"
fi

echo ""
echo "═══════════════════════════════════════"
echo "  Build complete!"
echo "═══════════════════════════════════════"
