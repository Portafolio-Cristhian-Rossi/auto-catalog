@echo off
REM Levanta el inventario y abre el navegador. Cerrar esta ventana apaga la app.
cd /d "%~dp0"

REM Instalado con el instalador: trae su propio Python en python\.
REM En la PC de desarrollo: usa el entorno .venv, y lo crea si no existe.
set PY=python\python.exe
if exist %PY% goto python_listo
set PY=.venv\Scripts\python.exe
if not exist %PY% (
    echo Instalando por primera vez, puede tardar unos minutos...
    python -m venv .venv || goto error
    %PY% -m pip install -q -r requirements.txt || goto error
)
:python_listo

REM Si todavía no hay base, es la primera vez: después de crearla se cargan
REM los datos que vienen con el instalador.
set PRIMERA_VEZ=
if not exist data\inventario.sqlite3 set PRIMERA_VEZ=1

%PY% manage.py migrate --noinput || goto error

if defined PRIMERA_VEZ if exist datos-iniciales.zip (
    echo Cargando los productos y las fotos...
    %PY% manage.py restaurar_backup datos-iniciales.zip --si || goto error
    %PY% manage.py migrate --noinput || goto error
    REM El backup automático de antes de restaurar es de la base vacía: este ya
    REM tiene los datos cargados.
    %PY% manage.py backup
)

%PY% manage.py primer_usuario || goto error

REM Backup del día. Si falla (disco externo desconectado) la app arranca igual:
REM la pantalla de inicio avisa cuándo fue el último.
%PY% manage.py backup --diario

start "" http://localhost:8000/
%PY% manage.py runserver 127.0.0.1:8000
goto :eof

:error
echo.
echo Hubo un error al iniciar. Avisale a quien te instalo el sistema.
pause
