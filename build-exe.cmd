@echo off
setlocal
cd /d "%~dp0"

rem Pin the builder and fix timestamps so repeated builds are stable.
set "PYTHONHASHSEED=0"
set "SOURCE_DATE_EPOCH=315532800"

set "PY=py -3"
where py >nul 2>nul
if errorlevel 1 set "PY=python"

if not exist ".venv\Scripts\python.exe" (
    echo Creating the build environment...
    %PY% -m venv .venv
    if errorlevel 1 goto :fail
)

echo Preparing PyInstaller...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --quiet ^
    "pyinstaller==6.22.3" "pyinstaller-hooks-contrib==2026.10"
if errorlevel 1 goto :fail

if exist "build" rmdir /s /q "build"
mkdir "build\spec"

echo.
echo Building dist\Rebirth.exe...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed --noupx ^
    --icon "%~dp0rebirth\assets\icon.ico" ^
    --add-data "%~dp0rebirth\assets\icon.png;rebirth/assets" ^
    --add-data "%~dp0rebirth\assets\devices;rebirth/assets/devices" ^
    --name Rebirth --distpath dist --specpath build\spec --paths . Rebirth.pyw
if errorlevel 1 goto :fail

echo.
echo Building dist\RebirthCLI.exe...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --console --noupx ^
    --icon "%~dp0rebirth\assets\icon.ico" ^
    --name RebirthCLI --distpath dist --specpath build\spec --paths . RebirthCLI.py
if errorlevel 1 goto :fail

echo.
echo Built:
echo   dist\Rebirth.exe
echo   dist\RebirthCLI.exe
exit /b 0

:fail
echo.
echo Build failed.
exit /b 1
