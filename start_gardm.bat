@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo   GARDM - Local Document Intelligence
echo ============================================
echo.

if not exist "venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found at "%~dp0venv\Scripts\python.exe".
    pause
    exit /b 1
)

if not exist "frontend\node_modules" (
    echo [ERROR] Frontend dependencies not installed. Run "npm install" in frontend\.
    pause
    exit /b 1
)

echo [1/2] Starting FastAPI Backend...
start "GARDM Backend" cmd /k "cd /d "%~dp0" && call start_backend.bat"

echo [2/2] Starting React Frontend...
start "GARDM Frontend" cmd /k "cd /d "%~dp0" && call start_frontend.bat"

echo.
echo GARDM is starting in two terminal windows:
echo   Frontend: http://localhost:5173
echo   Backend:  http://localhost:8000
echo   API Docs: http://localhost:8000/docs
echo.
echo Note: Ensure Ollama is running ("ollama serve") with "qwen3:4b" pulled.
pause
