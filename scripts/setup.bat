@echo off
REM HIK — Windows Setup Script
REM Creates virtual environment, installs dependencies, and sets up Electron.

echo.
echo ==============================
echo  HIK -- Windows Setup
echo ==============================
echo.

REM ─── Check Python ───
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Install from: https://www.python.org/downloads/
    pause
    exit /b 1
)

for /f "tokens=2 delims= " %%a in ('python --version 2^>^&1') do set PY_VER=%%a
echo [OK] Python detected: %PY_VER%

REM ─── Create Virtual Environment ───
if not exist ".venv" (
    echo [INFO] Creating virtual environment...
    python -m venv .venv
) else (
    echo [OK] Virtual environment already exists
)

REM Activate
call .venv\Scripts\activate.bat
echo [OK] Virtual environment activated

REM ─── Upgrade pip ───
echo [INFO] Upgrading pip...
pip install --upgrade pip --quiet

REM ─── Install Python dependencies ───
echo [INFO] Installing Python dependencies...
pip install -r requirements.txt --quiet
echo [OK] Python dependencies installed

REM ─── Create runtime directories ───
echo [INFO] Creating runtime directories...
if not exist "logs" mkdir logs
if not exist "cache\tts" mkdir cache\tts
if not exist "chroma_data" mkdir chroma_data
if not exist "data" mkdir data
if not exist "models" mkdir models

REM ─── Copy .env template ───
if not exist "config\.env" (
    copy config\.env.example config\.env >nul
    echo [OK] Created config\.env from template
) else (
    echo [OK] config\.env already exists
)

REM ─── Setup Electron ───
if exist "gui\frontend\package.json" (
    echo [INFO] Installing Electron dependencies...
    cd gui\frontend
    npm install --quiet
    cd ..\..
    echo [OK] Electron dependencies installed
) else (
    echo [INFO] GUI frontend not yet created (Phase 7)
)

echo.
echo [OK] HIK setup complete!
echo.
echo To run HIK:
echo   .venv\Scripts\activate
echo   python main.py
echo.
pause
