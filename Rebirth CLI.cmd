@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m rebirth %*
    goto :done
)

where python >nul 2>nul
if %errorlevel%==0 (
    python -m rebirth %*
    goto :done
)

echo.
echo   Python 3.8 or newer is required.
echo   Install it from https://www.python.org/downloads/windows/
echo   and tick "Add python.exe to PATH".
echo.

:done
if "%~1"=="" pause
endlocal
