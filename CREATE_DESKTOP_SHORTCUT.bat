@echo off
setlocal
chcp 65001 >nul
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0create_shortcut.ps1"
if errorlevel 1 (
    echo.
    echo Could not create the desktop shortcut.
    pause
    exit /b 1
)
pause
