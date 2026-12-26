@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-vice-banks.ps1"
if errorlevel 1 (
  echo.
  echo Vice Banks could not start. Check the message above.
  pause
)
