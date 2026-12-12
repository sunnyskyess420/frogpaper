@echo off
REM ════════════════════════════════════════════════════════
REM  FrogPaper Launcher
REM  Double-click to run, or add to Windows Task Scheduler
REM ════════════════════════════════════════════════════════

REM ── EDIT THIS LINE: point it to your Python install ──────
REM  Find your Python path by running: where python
REM  in a Command Prompt window.
REM  FrogPaper now finds a working interpreter itself. Override the search
REM  with:  set FROGPAPER_PYTHON=C:\path\to\python.exe
call "%~dp0find_python.bat"
if errorlevel 1 (
    echo No working Python 3.11+ found.
    echo Install it from https://www.python.org/downloads/ or set
    echo   FROGPAPER_PYTHON=C:\path\to\python.exe
    pause
    exit /b 1
)

REM ── EDIT THIS LINE: point it to your project folder ──────
set PROJECT_DIR=%~dp0

REM ── Run the app ───────────────────────────────────────────
cd /d "%PROJECT_DIR%"
%PYTHON% main.py

REM ── Keep the window open so you can read the output ───────
pause
