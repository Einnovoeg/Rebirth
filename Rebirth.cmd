@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    where python >nul 2>nul
    if errorlevel 1 (
        echo.
        echo   Rebirth needs Python 3.8 or newer.
        echo   Install it from https://www.python.org/downloads/windows/
        echo   and tick "Add python.exe to PATH".
        echo.
        echo   The terminal version is still here: "Rebirth CLI.cmd"
        echo.
        pause
        exit /b 1
    )
    set "PY=python"
) else (
    set "PY=py -3"
)

%PY% -c "import tkinter" >nul 2>nul
if errorlevel 1 (
    echo.
    echo   This Python does not include tkinter, which the desktop app needs.
    echo   Re-run the Python installer, choose Modify, and tick "tcl/tk and IDLE".
    echo.
    pause
    exit /b 1
)

set "PYW="
where pyw >nul 2>nul && set "PYW=pyw -3"
if not defined PYW (
    where pythonw >nul 2>nul && set "PYW=pythonw"
)
if not defined PYW (
    echo.
    echo   pythonw.exe was not found. Re-run the Python installer and tick
    echo   "Add python.exe to PATH", or start the app with:
    echo       %PY% rebirth.pyw
    echo.
    pause
    exit /b 1
)

start "Rebirth" %PYW% "%~dp0Rebirth.pyw"
endlocal
