@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
py -3.12 -m venv .venv 2>nul
if exist ".venv\Scripts\python.exe" goto install
py -3.13 -m venv .venv 2>nul
if exist ".venv\Scripts\python.exe" goto install
python -m venv .venv
if errorlevel 1 goto failed
:install
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
echo Open http://127.0.0.1:7860 if the browser does not start. Press Ctrl+C to stop.
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Check Python 3.12 or 3.13, internet access, and the error above.
pause
exit /b 1
