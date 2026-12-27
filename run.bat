@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo The program is not set up yet. Please run setup.bat first.
    echo.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" main.py %*
set "EXIT_CODE=%errorlevel%"

rem Keep the window open, so that the error message stays readable
if not "%EXIT_CODE%"=="0" (
    echo.
    pause
)

exit /b %EXIT_CODE%
