@echo off
rem Double click: starts the flash assistant (ota.py web). The window stays open, so an error can be read.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python ota.py web %*) else (py -3 ota.py web %*)
pause
