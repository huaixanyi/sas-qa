@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title SAS-QA Launcher
cls

echo ========================================================
echo   SAS-QA AI Survey System - One-Click Launcher
echo ========================================================
echo.
echo [*] Checking and resolving port allocations...

:: Check Backend Port (default: 8000)
set BACKEND_PORT=8000
:CHECK_BACKEND
netstat -ano -p tcp | findstr /r /c:":!BACKEND_PORT! .*LISTENING" >nul 2>nul
if not errorlevel 1 (
    echo   [Backend] Port !BACKEND_PORT! is occupied, trying port !BACKEND_PORT! + 1...
    set /a BACKEND_PORT+=1
    goto CHECK_BACKEND
)
echo   [Backend] Available port confirmed: !BACKEND_PORT!

:: Check Frontend Port (default: 5173)
set FRONTEND_PORT=5173
:CHECK_FRONTEND
netstat -ano -p tcp | findstr /r /c:":!FRONTEND_PORT! .*LISTENING" >nul 2>nul
if not errorlevel 1 (
    echo   [Frontend] Port !FRONTEND_PORT! is occupied, trying port !FRONTEND_PORT! + 1...
    set /a FRONTEND_PORT+=1
    goto CHECK_FRONTEND
)
echo   [Frontend] Available port confirmed: !FRONTEND_PORT!

:: Exit delayed expansion and export resolved ports
endlocal & set "BACKEND_PORT=%BACKEND_PORT%" & set "FRONTEND_PORT=%FRONTEND_PORT%"

echo.
echo [1/3] Starting Backend Engine (Port %BACKEND_PORT%)...
start "SAS-QA Backend (%BACKEND_PORT%)" cmd /k "cd /d "%~dp0" && python backend/run.py --port %BACKEND_PORT%"

echo [2/3] Starting Frontend Dev Server (Port %FRONTEND_PORT%)...
start "SAS-QA Frontend (%FRONTEND_PORT%)" cmd /k "cd /d "%~dp0" && set "VITE_BACKEND_PORT=%BACKEND_PORT%" && pnpm dev --port %FRONTEND_PORT%"

echo [3/3] Opening Browser...
timeout /t 3 >nul 2>nul || ping 127.0.0.1 -n 4 >nul
start http://localhost:%FRONTEND_PORT%/

echo.
echo ========================================================
echo   Services started in separate windows successfully!
echo   - Portal:    http://localhost:%FRONTEND_PORT%/
echo   - Workbench: http://localhost:%FRONTEND_PORT%/workbench
echo   - Backend:   http://localhost:%BACKEND_PORT%/api/v1/docs
echo ========================================================
echo.
echo Press any key to close this launcher (services keep running)...
pause >nul
