@echo off
echo ============================================================
echo   MSRTC Bot - Setup and Run
echo ============================================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Please install Python 3.10+
    pause
    exit /b 1
)

echo [1/3] Installing Playwright...
pip install playwright --quiet

echo [2/3] Installing Chromium browser...
python -m playwright install chromium

echo [3/3] Setup complete!
echo.
echo ============================================================
echo   Running MSRTC Bot for TODAY...
echo ============================================================
python msrtc_bot.py
pause
