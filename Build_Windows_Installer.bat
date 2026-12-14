@echo off
title Building Universal AI Workspace Windows Installer (Setup.exe)
color 0B
cd /d "%~dp0"

echo ============================================================================
echo   Universal AI Workspace v0.3.0 - Windows Distributable Installer Builder
echo   Outputs: Setup.exe + Portable.exe (NO Python/Node/PowerShell for users!)
echo ============================================================================
echo.

echo [1/4] Installing PyInstaller and bundling standalone backend-server.exe...
python -m pip install --quiet pyinstaller
if errorlevel 1 (
    echo ERROR: Python/pip failed. Make sure Python is installed on this build PC.
    pause
    exit /b 1
)

python -m PyInstaller --noconfirm --onefile --noconsole --name backend-server --distpath "%~dp0backend_dist" --workpath "%~dp0build_tmp" --specpath "%~dp0build_tmp" --add-data "backend\migrations;backend\migrations" --hidden-import uvicorn.logging --hidden-import uvicorn.loops.auto --hidden-import uvicorn.protocols.http.auto --hidden-import uvicorn.protocols.websockets.auto --hidden-import uvicorn.lifespan.on backend\run_server.py
if errorlevel 1 (
    echo ERROR: PyInstaller failed to build backend-server.exe.
    pause
    exit /b 1
)

echo.
echo [2/4] Building production React UI (frontend\dist)...
cd /d "%~dp0frontend"
call npm.cmd install --no-audit --no-fund
call npm.cmd run build
if errorlevel 1 (
    echo ERROR: Frontend build failed.
    pause
    exit /b 1
)

echo.
echo [3/4] Installing Electron Builder dependencies...
cd /d "%~dp0desktop"
set ELECTRON_SKIP_BINARY_DOWNLOAD=
call npm.cmd install --no-audit --no-fund
if errorlevel 1 (
    echo ERROR: Desktop npm install failed.
    pause
    exit /b 1
)

echo.
echo [4/4] Packaging Windows Setup.exe and Portable.exe...
call npm.cmd run package:win
if errorlevel 1 (
    echo ERROR: electron-builder failed.
    pause
    exit /b 1
)

echo.
echo ============================================================================
echo   SUCCESS! Your distributable Windows installer is ready in:
echo   %~dp0dist-installers
echo   Send that Setup.exe to anyone - they just double-click and install!
echo ============================================================================
explorer "%~dp0dist-installers"
pause
