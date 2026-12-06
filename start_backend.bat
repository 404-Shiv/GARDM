@echo off
setlocal
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found at D:\GAR\GARDM\venv\Scripts\python.exe
    echo Create it with Python 3.11 and install backend\requirements.txt.
    pause
    exit /b 1
)

set HF_HOME=%~dp0models
echo Starting GARDM FastAPI backend on http://127.0.0.1:8000 ...
echo API Docs: http://127.0.0.1:8000/docs

cd /d "%~dp0backend"
"%~dp0venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
