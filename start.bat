@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" if not exist ".VENV\Scripts\python.exe" (
    echo [INFO] Virtual environment not found. Running automatic installation...
    powershell -ExecutionPolicy Bypass -File "%~dp0install.ps1"
    if %errorlevel% neq 0 (
        echo [ERROR] Installation failed.
        pause
        exit /b 1
    )
)

echo Starting Auto-VHS-Deinterlacer...
REM Safely forward all drag-and-drop arguments with strict parameter quoting
set "CMD_ARGS="
:loop_args
if "%~1"=="" goto run_app
set CMD_ARGS=%CMD_ARGS% "%~1"
shift
goto loop_args

:run_app
set "PYTHON_EXE=.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=.VENV\Scripts\python.exe"
REM The text interface keeps its results on screen until it is closed, then leaves this file: no second pause.
set "AUTO_VHS_CLOSED_FILE=%TEMP%\auto-vhs-closed-%RANDOM%%RANDOM%.txt"
"%PYTHON_EXE%" auto_deinterlancer_tui.py --no-pause %CMD_ARGS%
set "RC=%errorlevel%"
if exist "%AUTO_VHS_CLOSED_FILE%" (
    del "%AUTO_VHS_CLOSED_FILE%"
    exit /b %RC%
)
echo.
if %RC% neq 0 (
    echo [APP ERROR] The application crashed or exited with an error.
) else (
    echo Application finished.
)
pause
exit /b %RC%
