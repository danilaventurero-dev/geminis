@echo off
REM Script para configurar actualización automática en Windows Task Scheduler
REM Ejecuta auto_update_system.py cada 30 minutos

echo ========================================
echo CONFIGURANDO ACTUALIZACION AUTOMATICA
echo ========================================
echo.

REM Obtener la ruta actual
set SCRIPT_DIR=%~dp0
set PYTHON_SCRIPT=%SCRIPT_DIR%auto_update_system.py

echo Ruta del script: %PYTHON_SCRIPT%
echo.

REM Crear tarea en Task Scheduler
echo Creando tarea en Task Scheduler...
echo La tarea se ejecutara cada 30 minutos
echo.

schtasks /create /tn "ValueBetting_AutoUpdate" /tr "py \"%PYTHON_SCRIPT%\"" /sc minute /mo 30 /f

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ========================================
    echo TAREA CREADA EXITOSAMENTE
    echo ========================================
    echo.
    echo La actualizacion automatica se ejecutara cada 30 minutos
    echo.
    echo Para ver la tarea:
    echo   schtasks /query /tn "ValueBetting_AutoUpdate"
    echo.
    echo Para ejecutar manualmente:
    echo   schtasks /run /tn "ValueBetting_AutoUpdate"
    echo.
    echo Para eliminar la tarea:
    echo   schtasks /delete /tn "ValueBetting_AutoUpdate" /f
    echo.
) else (
    echo.
    echo ========================================
    echo ERROR AL CREAR LA TAREA
    echo ========================================
    echo.
    echo Asegurate de ejecutar este script como Administrador
    echo.
)

pause
