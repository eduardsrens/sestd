@echo off
setlocal
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
if "%~1"=="" if exist "%~dp0.venv\Scripts\pythonw.exe" (
    "%~dp0.venv\Scripts\python.exe" -B -c "from PySide6 import QtWidgets" >nul 2>&1
    if not errorlevel 1 (
        start "" "%~dp0.venv\Scripts\pythonw.exe" -B "%~dp0app.py"
        exit /b 0
    )
)
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" -B "%~dp0tester.py" %*
) else if exist "%~dp0..\Nesteruks\.venv\Scripts\python.exe" (
    "%~dp0..\Nesteruks\.venv\Scripts\python.exe" -B "%~dp0tester.py" %*
) else (
    python -B "%~dp0tester.py" %*
)
exit /b %errorlevel%
