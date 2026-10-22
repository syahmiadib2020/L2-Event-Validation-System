@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Python environment is missing. Follow the setup steps in README.txt.
    pause
    exit /b 1
)
echo Open http://127.0.0.1:5000 in your browser.
echo Press Ctrl+C to stop the app.
echo Or double-click stop_app.bat in this folder.
".venv\Scripts\python.exe" -B app.py
pause
