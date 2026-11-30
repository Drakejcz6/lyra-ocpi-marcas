@echo off
REM ============================================================================
REM  start-dev.bat — Lanza frontend, backend (Django) y Celery en 3 ventanas.
REM  Uso: doble clic o `start-dev.bat` desde la raíz del proyecto.
REM ============================================================================

setlocal EnableDelayedExpansion

REM ============================================================================
REM  CONFIGURACIÓN — ajusta si tu estructura cambia
REM ============================================================================
set "BACKEND_PORT=8000"
set "FRONTEND_CMD=npm run dev"
set "CELERY_CMD=celery -A config worker -l info --pool=solo"
REM  ↑ --pool=solo es OBLIGATORIO en Windows (prefork no funciona).
REM     Si tienes muchos jobs, prueba --pool=threads --concurrency=4.

REM  Descomenta si quieres levantar Redis también en una 4ª ventana:
REM set "START_REDIS=1"
REM set "REDIS_CMD=redis-server"

REM ============================================================================
REM  RUTAS — no tocar salvo que muevas carpetas
REM ============================================================================
set "ROOT=%~dp0"
set "BACKEND_DIR=%ROOT%backend"
set "FRONTEND_DIR=%ROOT%frontend"
set "VENV_ACTIVATE=%BACKEND_DIR%\venv\Scripts\activate.bat"

REM  Compatibilidad: algunos entornos usan .venv en vez de venv
if not exist "%VENV_ACTIVATE%" (
    if exist "%BACKEND_DIR%\.venv\Scripts\activate.bat" (
        set "VENV_ACTIVATE=%BACKEND_DIR%\.venv\Scripts\activate.bat"
    )
)

REM ============================================================================
REM  VERIFICACIONES
REM ============================================================================
echo.
echo ============================================================
echo   OCPI - Lanzador de entorno de desarrollo
echo ============================================================
echo.

if not exist "%BACKEND_DIR%" (
    echo [ERROR] No existe la carpeta backend: %BACKEND_DIR%
    goto :error
)
if not exist "%VENV_ACTIVATE%" (
    echo [ERROR] No se encontro el venv.
    echo         Buscado en: %BACKEND_DIR%\venv\Scripts\activate.bat
    echo         Y tambien: %BACKEND_DIR%\.venv\Scripts\activate.bat
    echo.
    echo         Crealo con:  cd backend  ^&^&  python -m venv venv
    echo                      backend\venv\Scripts\activate.bat
    echo                      pip install -e ".[dev]"
    goto :error
)

if exist "%FRONTEND_DIR%" (
    echo [OK] Frontend:  %FRONTEND_DIR%
) else (
    echo [WARN] No existe %FRONTEND_DIR% — se omite la ventana del frontend.
)

REM ============================================================================
REM  LANZAR VENTANAS
REM ============================================================================
echo.
echo Lanzando servicios...
echo.

REM --- 1) Backend (Django runserver) ---
start "OCPI - Backend (Django)" cmd /k "cd /d "%BACKEND_DIR%" && call "%VENV_ACTIVATE%" && python manage.py runserver 0.0.0.0:%BACKEND_PORT%"

REM --- 2) Celery worker ---
start "OCPI - Celery Worker" cmd /k "cd /d "%BACKEND_DIR%" && call "%VENV_ACTIVATE%" && %CELERY_CMD%"

REM --- 3) Frontend ---
if exist "%FRONTEND_DIR%" (
    start "OCPI - Frontend" cmd /k "cd /d "%FRONTEND_DIR%" && %FRONTEND_CMD%"
)

REM --- 4) Redis (opcional) ---
if defined START_REDIS (
    start "OCPI - Redis" cmd /k "%REDIS_CMD%"
)

REM ============================================================================
REM  RESUMEN
REM ============================================================================
echo.
echo ============================================================
echo   Servicios lanzados
echo ============================================================
echo.
echo   Backend :  http://localhost:%BACKEND_PORT%/
echo   API     :  http://localhost:%BACKEND_PORT%/api/v1/
echo   Admin   :  http://localhost:%BACKEND_PORT%/admin/
echo   Celery  :  (worker, sin UI — logs en su ventana)
if exist "%FRONTEND_DIR%" (
    echo   Frontend:  (mira la URL en su ventana; suele ser http://localhost:3000 o 5173^)
)
echo.
echo   Para detener todo:  stop-dev.bat
echo.
pause
exit /b 0

:error
echo.
echo Presiona cualquier tecla para salir...
pause >nul
exit /b 1