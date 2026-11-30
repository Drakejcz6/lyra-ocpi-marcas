@echo off
REM ============================================================================
REM  stop-dev.bat — Cierra todas las ventanas lanzadas por start-dev.bat
REM ============================================================================

echo.
echo Cerrando servicios de OCPI...
echo.

REM taskkill mata el árbol de procesos (-T) por título de ventana.
REM El /F fuerza el cierre; el 2^>nul silencia el error si no existe.

taskkill /FI "WINDOWTITLE eq OCPI - Backend*"  /T /F 2>nul && echo [OK] Backend cerrado
taskkill /FI "WINDOWTITLE eq OCPI - Celery*"   /T /F 2>nul && echo [OK] Celery cerrado
taskkill /FI "WINDOWTITLE eq OCPI - Frontend*" /T /F 2>nul && echo [OK] Frontend cerrado
taskkill /FI "WINDOWTITLE eq OCPI - Redis*"    /T /F 2>nul && echo [OK] Redis cerrado

echo.
echo Listo.
pause