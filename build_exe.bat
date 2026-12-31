@echo off
setlocal
cd /d "%~dp0"
echo ==============================================
echo   TanghalDeck - consistent Windows build
echo   Standard Python: 3.12
echo ==============================================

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

echo Python 3.12 not found. Installing it with winget (your other Python versions stay)...
where winget >nul 2>nul
if errorlevel 1 goto needpython
winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
rem this window does not see the new PATH yet, so look in the install folders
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

echo Using:
%PY% --version
for /f %%V in ('%PY% -c "from app_version import APP_VERSION; print(APP_VERSION)"') do set "APP_VERSION=%%V"
if not defined APP_VERSION goto versionfail

echo.
echo [1/4] Installing the shared dependency set...
%PY% -m pip install --no-warn-script-location --upgrade pip
if errorlevel 1 goto pipfail
%PY% -m pip install --no-warn-script-location -r packaging\requirements-build.txt
if errorlevel 1 goto pipfail
%PY% -m pip check
if errorlevel 1 goto pipfail

echo.
echo [2/4] Building application and portable ZIP...
%PY% packaging\build_windows.py
if errorlevel 1 goto buildfail

echo.
echo [3/4] Locating Inno Setup...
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
echo.
echo [4/4] Building installer...
"%ISCC%" "/DAppVersion=%APP_VERSION%" packaging\installer.iss
if errorlevel 1 goto isfail

echo.
echo ==============================================
echo  BUILD COMPLETE
echo  Installer : installer_output\TanghalDeck_Setup.exe
echo  Portable  : TanghalDeck_Portable.zip
echo ==============================================
goto done

:versionfail
echo ERROR: Could not read APP_VERSION from app_version.py. Fix the version file before building.
goto done

:needpython
echo ERROR: Python 3.12 with Tcl/Tk is required for a consistent build.
echo Install Python 3.12 and make sure Tcl/Tk is selected.
goto done
:noinstaller
echo Inno Setup could not be found or installed.
echo The portable build is available: TanghalDeck_Portable.zip
goto done
:pipfail
echo Dependency installation or pip validation failed. Read the error above.
goto done
:buildfail
echo Application or portable ZIP build failed. Read the error above.
goto done
:isfail
echo Installer compilation failed. Read the error above.
:done
echo.
pause
endlocal
