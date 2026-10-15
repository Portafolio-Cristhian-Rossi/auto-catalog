@echo off
REM Levanta el inventario y abre el navegador. Cerrar esta ventana apaga la app.
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    echo Instalando por primera vez, puede tardar unos minutos...
    python -m venv .venv || goto error
    .venv\Scripts\python -m pip install -q -r requirements.txt || goto error
)

.venv\Scripts\python manage.py migrate --noinput || goto error

start "" http://localhost:8000/
.venv\Scripts\python manage.py runserver 127.0.0.1:8000
goto :eof

:error
echo.
echo Hubo un error al iniciar. Avisale a quien te instalo el sistema.
pause
