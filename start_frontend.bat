@echo off
setlocal
cd /d "%~dp0frontend"

if not exist "node_modules" (
    echo [ERROR] Frontend node_modules not found. Run "npm install" inside frontend\ first.
    pause
    exit /b 1
)

echo Starting GARDM React frontend on http://localhost:5173 ...
npm run dev
