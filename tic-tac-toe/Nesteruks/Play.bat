@echo off
cd /d "%~dp0"
if exist "%ProgramFiles%\Inkscape\bin\python.exe" (
    "%ProgramFiles%\Inkscape\bin\python.exe" -B game.py
) else (
    python -B game.py
)
if errorlevel 1 pause
