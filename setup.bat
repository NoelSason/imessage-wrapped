@echo off
setlocal enabledelayedexpansion
rem One-time setup for Windows. Safe to run again at any point.
rem
rem It builds a private Python environment inside this folder so nothing is
rem installed system-wide and nothing else on the machine is touched. Deleting
rem the folder removes every trace.

cd /d "%~dp0"

echo.
echo Setting up iMessage Wrapped
echo This takes about a minute. It only has to happen once.
echo.

rem --- 1. Python -------------------------------------------------------------
rem The `py` launcher ships with the python.org installer and is the reliable
rem way in. Plain `python` on a fresh Windows is a stub that opens the Microsoft
rem Store instead of running anything, so it is only tried second and is checked
rem by actually running it.
set "PY="
py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY (
  python -c "import sys" >nul 2>&1 && set "PY=python"
)

if not defined PY (
  echo Python isn't installed yet.
  echo.
  echo   1. Go to https://www.python.org/downloads/
  echo   2. Click the big yellow "Download Python" button.
  echo   3. Run the installer. TICK THE BOX at the bottom that says
  echo      "Add python.exe to PATH" -- this is the step everyone misses.
  echo   4. Click "Install Now" and wait for it to finish.
  echo   5. CLOSE this window, open a new one, and run setup again.
  echo.
  exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
if errorlevel 1 (
  echo Your Python is too old -- this needs 3.9 or newer.
  echo Install a current version from https://www.python.org/downloads/
  echo and run setup again.
  exit /b 1
)
for /f "delims=" %%v in ('%PY% -c "import sys; print('%%d.%%d' %% sys.version_info[:2])"') do set "VERSION=%%v"
echo   [ok] Python !VERSION!

rem --- 2. Private environment -------------------------------------------------
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv
  if errorlevel 1 (
    echo Could not create the environment.
    echo Try reinstalling Python from https://www.python.org/downloads/
    exit /b 1
  )
)
echo   [ok] private environment

rem --- 3. The one dependency --------------------------------------------------
.venv\Scripts\python.exe -c "import cryptography" >nul 2>&1
if errorlevel 1 (
  echo   installing...
  .venv\Scripts\python.exe -m pip install --quiet --upgrade pip >nul 2>&1
  .venv\Scripts\python.exe -m pip install --quiet cryptography
  if errorlevel 1 (
    echo Could not install the encryption library.
    echo Check that you're online, then run setup again.
    exit /b 1
  )
)
echo   [ok] encryption library

echo.
echo Done.
echo.
echo Now run:
echo.
echo     .\wrapped
echo.
