@echo off
setlocal
title ChessVerse - Setup and Launcher
cd /d "%~dp0"

echo ==================================================
echo   CHESSVERSE - AUTO SETUP AND LAUNCHER
echo ==================================================
echo.

set "PYTHON_LAUNCHER="

where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys; raise SystemExit(sys.version_info < (3, 10))" >nul 2>nul
    if not errorlevel 1 set "PYTHON_LAUNCHER=py -3"
)

if not defined PYTHON_LAUNCHER (
    where python >nul 2>nul
    if not errorlevel 1 (
        python -c "import sys; raise SystemExit(sys.version_info < (3, 10))" >nul 2>nul
        if not errorlevel 1 set "PYTHON_LAUNCHER=python"
    )
)

if not defined PYTHON_LAUNCHER (
    echo [ERROR] Python 3.10 or newer was not found.
    echo Install Python from https://www.python.org/downloads/
    echo Then run this file again.
    pause
    exit /b 1
)

if not exist "venv\Scripts\python.exe" (
    echo [1/3] Creating the project's virtual environment...
    %PYTHON_LAUNCHER% -m venv venv
    if errorlevel 1 goto SETUP_FAILED
)

venv\Scripts\python.exe -c "import sys; raise SystemExit(sys.version_info < (3, 10))" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] The existing venv was created with Python older than 3.10.
    echo Remove the project's venv folder and run this file again.
    goto SETUP_FAILED
)

echo [2/3] Installing required Python libraries...
venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto SETUP_FAILED

if not exist "data" mkdir "data"
if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [INFO] Created .env from .env.example. Optional settings are documented in README.md.
    )
)

echo.
echo [3/3] Starting ChessVerse...
echo.
venv\Scripts\python.exe main.py
if errorlevel 1 (
    echo.
    echo [ERROR] ChessVerse exited with an error.
    pause
    exit /b 1
)

endlocal
exit /b 0

:SETUP_FAILED
echo.
echo [ERROR] Setup failed. Check the message above and your internet connection.
pause
endlocal
exit /b 1
