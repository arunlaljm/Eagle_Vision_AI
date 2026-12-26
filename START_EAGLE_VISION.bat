@echo off
setlocal
title Eagle Vision AI Launcher

if exist "%~dp0.venv\Scripts\pythonw.exe" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0launcher\start.py"
    exit /b 0
)

where pyw >nul 2>&1
if not errorlevel 1 (
    start "" pyw -3 "%~dp0launcher\start.py"
    exit /b 0
)

where pythonw >nul 2>&1
if not errorlevel 1 (
    start "" pythonw "%~dp0launcher\start.py"
    exit /b 0
)

echo [ERROR] Python 3 with Tk support was not found.
echo Install Python 3 or restore the project .venv, then try again.
pause
endlocal
