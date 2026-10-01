@echo off
cd /d "%~dp0"
echo Starting Glint (Photo Selector)...
".venv\Scripts\python.exe" main.py
if errorlevel 1 (
    echo.
    echo Application exited with error.
    pause
)
