@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo The program is not set up yet. Please run setup.bat first.
    echo.
    pause
    exit /b 1
)

rem pythonw.exe has no console window, the output goes to the logs folder
start "" ".venv\Scripts\pythonw.exe" main.py %*
