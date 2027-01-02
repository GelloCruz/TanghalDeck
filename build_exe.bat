@echo off
setlocal
cd /d "%~dp0"
title TanghalDeck Build

echo ==============================================
echo   TanghalDeck - Smart Build
echo   Standard Python: 3.12
echo ==============================================
echo.
echo  [1] Development Build  - reuse cache, no ZIP/installer
echo  [2] Installer Only     - use existing dist build
echo  [3] Release Build      - clean build + portable ZIP + installer
echo  [Q] Quit
echo.
choice /c 123Q /n /m "Select build mode: "
if errorlevel 4 goto done
if errorlevel 3 (
  set "MODE=release"
  goto findpy
)
if errorlevel 2 (
  set "MODE=installer-only"
  goto findpy
)
if errorlevel 1 (
  set "MODE=development"
  goto findpy
)
goto done

:findpy
set "PY="
where py >nul 2>nul
if not errorlevel 1 (
  py -3.12 -c "import tkinter,sys; assert sys.version_info[:2] == (3,12)" >nul 2>nul
  if not errorlevel 1 set "PY=py -3.12"
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 (
    python -c "import tkinter,sys; assert sys.version_info[:2] == (3,12)" >nul 2>nul
    if not errorlevel 1 set "PY=python"
  )
)
if defined PY goto havepy

echo Python 3.12 not found. Installing it with winget...
where winget >nul 2>nul
if errorlevel 1 goto needpython
winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
set "PYDIR="
for %%P in ("%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python312\python.exe") do (
  if not defined PYDIR if exist %%P set "PYDIR=%%~dpP"
)
if not defined PYDIR goto needpython
set "PATH=%PYDIR%;%PATH%"
set "PY=python"
%PY% -c "import tkinter" >nul 2>nul
if errorlevel 1 goto needpython

:havepy
echo.
echo Using:
%PY% --version

if "%MODE%"=="installer-only" goto installeronly

echo.
echo Checking/installing build dependencies...
%PY% -m pip install --disable-pip-version-check --no-warn-script-location -r packaging\requirements-build.txt
if errorlevel 1 goto pipfail
%PY% -m pip check
if errorlevel 1 goto pipfail

echo.
echo Starting %MODE% build...
%PY% packaging\build_windows.py --mode %MODE%
if errorlevel 1 goto buildfail
if "%MODE%"=="development" goto devdone
goto locateiscc

:installeronly
echo.
%PY% packaging\build_windows.py --mode installer-only
if errorlevel 1 goto buildfail
goto locateiscc

:locateiscc
echo.
echo Locating Inno Setup...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if defined ISCC goto haveiscc

echo Inno Setup not found. Trying to install it with winget...
where winget >nul 2>nul
if errorlevel 1 goto noinstaller
winget install -e --id JRSoftware.InnoSetup --silent --accept-package-agreements --accept-source-agreements
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if defined ISCC goto haveiscc
goto noinstaller

:haveiscc
for /f %%V in ('%PY% -c "from app_version import APP_VERSION; print(APP_VERSION)"') do set "APP_VERSION=%%V"
if not defined APP_VERSION goto versionfail
echo.
echo Building installer for TanghalDeck %APP_VERSION%...
"%ISCC%" "/DAppVersion=%APP_VERSION%" packaging\installer.iss
if errorlevel 1 goto isfail

echo.
echo ==============================================
echo  BUILD COMPLETE
echo  Installer : installer_output\TanghalDeck_Setup.exe
if "%MODE%"=="release" echo  Portable  : TanghalDeck_Portable.zip
echo ==============================================
goto done

:devdone
echo.
echo DEVELOPMENT BUILD COMPLETE
echo Application: dist\TanghalDeck
echo Portable ZIP and installer were skipped.
goto done

:versionfail
echo ERROR: Could not read APP_VERSION from app_version.py.
goto done
:needpython
echo ERROR: Python 3.12 with Tcl/Tk is required.
goto done
:noinstaller
echo Inno Setup could not be found or installed.
goto done
:pipfail
echo Dependency installation or pip validation failed.
goto done
:buildfail
echo Build step failed. Read the error above.
goto done
:isfail
echo Installer compilation failed.
:done
echo.
pause
endlocal
