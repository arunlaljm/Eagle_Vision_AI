@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-eagle-vision.ps1"
if errorlevel 1 (
  echo.
  echo Eagle Vision could not start. Check the message above.
  pause
)
