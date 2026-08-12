@echo off
rem The launcher. Use `wrapped` rather than calling Python directly -- it finds
rem the environment setup built, and tells you to run setup if it isn't there.

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo.
  echo Not set up yet. Run this first:
  echo.
  echo     .\setup
  echo.
  exit /b 1
)

.venv\Scripts\python.exe -m imessage_wrapped %*
