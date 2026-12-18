@echo off
chcp 65001 >nul
echo === Updating Michanikos from GitHub ===
git -C "%~dp0" pull --ff-only
if errorlevel 1 (
    echo Update failed. Check your internet connection or ask for help.
    pause
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
echo.
pause
