@echo off
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    py main.py
    exit /b
)

where python >nul 2>nul
if %errorlevel%==0 (
    python main.py
    exit /b
)

if exist "%LOCALAPPDATA%\Programs\Python\python.exe" (
    "%LOCALAPPDATA%\Programs\Python\python.exe" main.py
    exit /b
)

echo Python nav atrasts PATH. Lūdzu instalēt Python un atzīmēt "Add Python to PATH".
pause
