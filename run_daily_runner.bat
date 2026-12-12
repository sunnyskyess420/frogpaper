@echo off
REM ════════════════════════════════════════════════════════
REM  FrogPaper Daily Runner
REM  Silent background runner for daily wallpaper generation
REM  Add to Windows Task Scheduler for automated daily runs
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

REM ── Run the daily runner silently ─────────────────────────
cd /d "%PROJECT_DIR%"
%PYTHON% daily_runner.py
