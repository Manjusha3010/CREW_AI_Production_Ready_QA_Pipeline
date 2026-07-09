@echo off
chcp 65001 >nul
title QA Pipeline UI
color 0A
cd /d "%~dp0.."

echo.
echo ============================================
echo   QA Pipeline UI
echo ============================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found at:
    echo   %CD%\.venv\Scripts\python.exe
    echo.
    echo Create it with:
    echo   python -m venv .venv
    echo   .venv\Scripts\pip install crewai crewai-tools python-dotenv mcp
    echo.
    pause
    exit /b 1
)

set PYTHONUNBUFFERED=1
echo Starting server at http://127.0.0.1:8765
echo.
echo IMPORTANT: Keep this window OPEN while using the UI.
echo Press Ctrl+C to stop the server.
echo.

".venv\Scripts\python.exe" -u ui\app.py
set EXIT_CODE=%ERRORLEVEL%

echo.
if %EXIT_CODE% NEQ 0 (
    echo [ERROR] UI exited with code %EXIT_CODE%
    echo If port 8765 is busy, close other UI windows and try again.
) else (
    echo Server stopped.
)
echo.
pause
exit /b %EXIT_CODE%
