@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 server.py --open
  goto end
)
where python >nul 2>nul
if not errorlevel 1 (
  python server.py --open
  goto end
)
echo Python 3.10+ not found. Install Python and run this file again.
:end
echo.
pause
