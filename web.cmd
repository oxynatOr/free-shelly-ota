@echo off
rem Double click: starts the flash assistant (ota.py web). The window stays open, so an error can be read.
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 goto launcher
python -c "" >nul 2>nul
if errorlevel 1 goto nopython
python ota.py web %*
goto end
:launcher
py -3 ota.py web %*
goto end
:nopython
echo Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" in the installer. Then start this file again.
:end
pause
