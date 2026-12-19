@echo off
rem Installs the Python packages (first run only) and starts MotionScript Studio.
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
set PY=python
where py >nul 2>nul && set PY=py -3
%PY% -c "import fastapi, uvicorn" 2>nul || %PY% -m pip install -r requirements.txt
%PY% run.py
pause
