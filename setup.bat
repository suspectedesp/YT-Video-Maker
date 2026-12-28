@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo YT-VIDEO-MAKER  -  Setup
echo ============================================================
echo.

rem --- Python 3.8 or newer --------------------------------------
rem Python is really started here: "python" may only be the shortcut
rem to the Microsoft Store.

echo [1/5] Looking for Python 3.8 or newer...

set "PYTHON="
call :try_python py -3
if not defined PYTHON call :try_python python

if not defined PYTHON (
    echo.
    echo FAILED: Python 3.8 or newer was not found.
    echo Install it from https://www.python.org/downloads/ and run setup again.
    goto :failed
)

%PYTHON% --version

rem --- Tkinter --------------------------------------------------

echo.
echo [2/5] Checking Tkinter...
%PYTHON% -c "import tkinter"

if errorlevel 1 (
    echo.
    echo FAILED: Tkinter is missing in this Python installation.
    echo Run the Python installer again, choose "Modify" and enable "tcl/tk and IDLE".
    goto :failed
)

rem --- Virtual environment --------------------------------------

echo.
echo [3/5] Preparing the virtual environment...

if exist ".venv\Scripts\python.exe" (
    echo Using the existing .venv folder.
) else (
    %PYTHON% -m venv .venv
)

if errorlevel 1 (
    echo.
    echo FAILED: The virtual environment could not be created.
    goto :failed
)

".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3, 8))"

if errorlevel 1 (
    echo.
    echo FAILED: The Python in the .venv folder does not work or is too old.
    echo Delete the .venv folder and run setup again.
    goto :failed
)

rem --- Packages -------------------------------------------------

echo.
echo [4/5] Installing the Python packages...
".venv\Scripts\python.exe" -m pip install -r requirements.txt

if errorlevel 1 (
    echo.
    echo FAILED: The Python packages could not be installed.
    echo Check your internet connection and run setup again.
    goto :failed
)

rem --- FFmpeg ---------------------------------------------------

echo.
echo [5/5] Looking for FFmpeg and FFprobe...

set "FFMPEG_FOUND="
if exist "ffmpeg.exe" if exist "ffprobe.exe" set "FFMPEG_FOUND=1"
if exist "core\ffmpeg.exe" if exist "core\ffprobe.exe" set "FFMPEG_FOUND=1"

if not defined FFMPEG_FOUND (
    where ffmpeg >nul 2>&1 && where ffprobe >nul 2>&1 && set "FFMPEG_FOUND=1"
)

if defined FFMPEG_FOUND (
    echo Found.
) else (
    echo.
    echo WARNING: FFmpeg and FFprobe were not found. The program needs both.
    echo Install them with:
    echo     winget install Gyan.FFmpeg
    echo and open a new window afterwards, or put ffmpeg.exe and ffprobe.exe
    echo next to main.py.
)

echo.
echo ============================================================
echo Setup finished. Start the program with run.bat
echo ============================================================
echo.
pause
exit /b 0


:failed
echo.
pause
exit /b 1


:try_python
%* -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>&1
if not errorlevel 1 set "PYTHON=%*"
exit /b 0
