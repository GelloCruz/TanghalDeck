@echo off
cd /d "%~dp0"

rem Prefer Python 3.12 / 3.13 / 3.11 (they have ready-made video packages), then any other Python.
set "PY="
for %%v in (3.12 3.13 3.11) do if not defined PY (py -%%v -c "import tkinter" >nul 2>nul && set "PY=py -%%v")
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo Python was not found.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH", then run this again.
  pause
  exit /b
)
echo Using:
%PY% --version
%PY% -c "import tkinter" >nul 2>nul
if errorlevel 1 (
  echo.
  echo This Python has no Tkinter, which the app needs.
  echo Reinstall Python and keep "tcl/tk and IDLE" ticked, or install Python 3.12 or 3.13.
  pause
  exit /b
)
echo.
echo Installing the application dependencies from packaging\requirements.txt...
%PY% -m pip install --upgrade pip
if errorlevel 1 goto pipfail
%PY% -m pip install -r packaging\requirements.txt
if errorlevel 1 goto pipfail
echo.
echo Starting TanghalDeck...
%PY% display_control.py
if errorlevel 1 (
  echo.
  echo The app stopped with an error. Read the message above, or open data\error_log.txt.
)
pause
exit /b 0

:pipfail
echo.
echo Dependency installation failed. Read the error above and check packaging\requirements.txt.
pause
exit /b 1
