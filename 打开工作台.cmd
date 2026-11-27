@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" goto setup
if not exist "node_modules\hyperframes\bin\hyperframes.mjs" goto setup
start "" /b ".venv\Scripts\pythonw.exe" -X utf8 "server.py" --open
exit /b
:setup
echo First launch: installing the project's Python and Node dependencies.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup.ps1"
if errorlevel 1 (
  pause
  exit /b 1
)
start "" /b ".venv\Scripts\pythonw.exe" -X utf8 "server.py" --open
