@echo off
REM ============================================================
REM  FrogPaper - find a working Python (3.11+)
REM ============================================================
REM
REM  Why this file exists: on Windows the Microsoft Store ships an
REM  "app execution alias" for python.exe. It sits on PATH, so
REM  `where python` finds it, but running it only prints
REM  "Python was not found; run without arguments to install from
REM  the Microsoft Store" and exits 9009. Any script that trusts
REM  `where python`, or runs `python` blindly, dies there even
REM  though a perfectly good interpreter is installed.
REM
REM  So every candidate is RUN with a version probe and the first
REM  one that answers 3.11+ wins. Callers use %PYTHON% unquoted:
REM
REM      call "%~dp0find_python.bat"
REM      if errorlevel 1 ...   (print your own advice)
REM      %PYTHON% main.py
REM
REM  Sets %PYTHON% to a full command: an absolute path when one
REM  exists, or "py -3.12" when the launcher is the way in.
REM  Exits 1 when nothing usable was found.
REM
REM  Override anything with:
REM      set FROGPAPER_PYTHON=C:\path\to\python.exe
REM ============================================================

set "PYTHON="

call :probe "%FROGPAPER_PYTHON%"
call :probe python
call :probe py -3.13
call :probe py -3.12
call :probe py -3.11
call :probe "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
call :probe "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
call :probe "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
call :probe "%ProgramFiles%\Python313\python.exe"
call :probe "%ProgramFiles%\Python312\python.exe"
call :probe "%ProgramFiles%\Python311\python.exe"
call :probe py -3
call :probe "%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe"
call :probe "%LOCALAPPDATA%\Python\pythoncore-3.13-64\python.exe"

if defined PYTHON exit /b 0
exit /b 1


:probe
REM %* is the command to try. Skip once a winner is set, and skip
REM empty candidates (an unset FROGPAPER_PYTHON arrives here as "").
if defined PYTHON exit /b 0
if "%~1"=="" exit /b 0
rem `call` so a candidate that turns out to be a .bat/.cmd (a shim, not a real
rem interpreter) returns here instead of replacing this script.
call %* -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
rem Error codes can be NEGATIVE (the Store stub returns 9009, the py launcher
rem returns -1610612730 for a missing runtime) and `if errorlevel 1` treats a
rem negative number as success. Compare the literal string instead.
if not "%errorlevel%"=="0" exit /b 0
set "PYTHON=%*"
exit /b 0
