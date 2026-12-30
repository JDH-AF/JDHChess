@echo off
setlocal
cd /d "%~dp0"
title JDH-Chess
chcp 65001 >nul
set PYTHONUTF8=1

where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
    if not errorlevel 1 (
        py -3 launcher.py
        goto :finished
    )
)

where python >nul 2>nul
if not errorlevel 1 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
    if not errorlevel 1 (
        python launcher.py
        goto :finished
    )
)

echo.
echo Python 3.10 or newer was not found.
echo Install Python from https://www.python.org/downloads/
echo During installation, enable the option "Add Python to PATH".
echo Then run START_GAME.bat again.
echo.
pause
exit /b 1

:finished
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo.
    echo The game closed with an error. Read the message above.
    pause
)
exit /b %RESULT%
