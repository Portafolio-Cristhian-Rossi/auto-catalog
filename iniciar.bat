@echo off
REM Abre AutoCatalog en su ventana.
cd /d "%~dp0"

REM Instalado con el instalador: trae su propio Python en python\.
REM En la PC de desarrollo: usa el entorno .venv, y lo crea si no existe.
set PY=python\python.exe
if exist %PY% goto python_listo
set PY=.venv\Scripts\python.exe
if exist %PY% goto python_listo
echo Instalando por primera vez, puede tardar unos minutos...
py -3 -m venv .venv || goto error
%PY% -m pip install -q -r requirements.txt || goto error

:python_listo
start "" %PY:python.exe=pythonw.exe% -m escritorio
goto :eof

:error
echo.
echo Hubo un error al instalar.
pause
