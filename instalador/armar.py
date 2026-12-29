"""Arma el instalador de Windows, en la carpeta entrega/.

    .venv\\Scripts\\python instalador\\armar.py           AutoCatalog-Setup-<versión>.exe
    .venv\\Scripts\\python instalador\\armar.py --datos   backup_..._datos-iniciales.zip

El instalador sale vacío: trae la aplicación con su propio Python y ningún dato. Es el
mismo que publica GitHub en cada versión.

Con --datos se arma aparte un .zip con los productos, fotos y el último catálogo de cada
tipo de esta PC, para cargar en otra desde la pantalla de bienvenida.

Necesita Inno Setup 6 (winget install JRSoftware.InnoSetup) e internet la primera vez,
para bajar el Python embebible de python.org.
"""

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parent.parent
INSTALADOR = RAIZ / "instalador"
ARMADO = INSTALADOR / "armado"
CACHE = INSTALADOR / "cache"
ENTREGA = RAIZ / "entrega"

# Tiene que ser la misma versión que el .venv, para que los paquetes compilados sirvan.
VERSION_PYTHON = platform.python_version()
URL_PYTHON = (
    f"https://www.python.org/ftp/python/{VERSION_PYTHON}/"
    f"python-{VERSION_PYTHON}-embed-amd64.zip"
)

# Qué del repositorio no va en el instalador.
NO_VIAJA = re.compile(r"^(instalador|docs|\.github|\.git\w*)(/|$)|(^|/)tests/")
# Lo que nunca puede aparecer en un instalador público (rutas relativas a la app).
PROHIBIDO = re.compile(
    r"^(data|backups|local|samples|entrega)/|\.sqlite3$|(^|/)secret_key\.txt$|\.zip$|\.pdf$|\.csv$"
)
# PyMuPDF declara paquetes para leer documentos con IA (más de 100 MB) que acá no se usan.
SIN_DEPENDENCIAS = ("pymupdf",)

# Se corre con `manage.py shell` sobre una copia de data/: deja el último catálogo de
# cada tipo (y borra los PDF sueltos de catálogos que ya no están), borra los usuarios y
# hace el backup.
LIMPIAR_Y_RESPALDAR = """
from pathlib import Path

from catalogos.models import CatalogoGenerado
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from respaldos import respaldo
from respaldos.models import ConfiguracionRespaldos

for tipo in CatalogoGenerado.objects.values_list("tipo", flat=True).distinct():
    del_tipo = CatalogoGenerado.objects.filter(tipo=tipo).order_by("-generado")
    for catalogo in del_tipo[1:]:
        catalogo.delete()
usados = {c.archivo.name for c in CatalogoGenerado.objects.all()}
for pdf in (Path(settings.MEDIA_ROOT) / "catalogos").glob("*.pdf"):
    if f"catalogos/{pdf.name}" not in usados:
        pdf.unlink()
get_user_model().objects.all().delete()
Session.objects.all().delete()
ConfiguracionRespaldos.objects.update(carpeta="")
print(respaldo.hacer_backup("datos-iniciales").ruta)
"""


def paso(texto):
    print(f"\n== {texto}", flush=True)


def correr(*comando, **kwargs):
    subprocess.run([str(c) for c in comando], check=True, **kwargs)


def bajar_python():
    zip_python = CACHE / Path(URL_PYTHON).name
    if not zip_python.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        print(f"Bajando {URL_PYTHON}")
        parcial = zip_python.with_suffix(".parcial")
        urllib.request.urlretrieve(URL_PYTHON, parcial)
        parcial.replace(zip_python)
    return zip_python


def viaja(relativo):
    return bool(relativo) and not NO_VIAJA.search(relativo)


def revisar_contenido(app):
    """Los archivos que no deberían estar en un instalador público."""
    rutas = (a.relative_to(app).as_posix() for a in app.rglob("*") if a.is_file())
    # Los paquetes de Python traen sus propios .zip y .csv.
    return sorted(
        r for r in rutas
        if PROHIBIDO.search(r) and not (r.startswith("python/") and r.endswith((".zip", ".csv", ".pdf")))
    )


def separar_requisitos(texto):
    lineas = [r.strip() for r in texto.splitlines() if r.strip() and not r.startswith("#")]
    sueltos = [r for r in lineas if r.lower().startswith(SIN_DEPENDENCIAS)]
    return [r for r in lineas if r not in sueltos], sueltos


def copiar_aplicacion(app):
    # Lo versionado y lo nuevo todavía sin commitear; nada de lo que ignora .gitignore.
    archivos = subprocess.run(
        ["git", "-C", RAIZ, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        check=True, capture_output=True, text=True, encoding="utf-8",
    ).stdout.split("\0")
    for relativo in archivos:
        if not viaja(relativo) or not (RAIZ / relativo).is_file():
            continue
        origen, destino = RAIZ / relativo, app / relativo
        destino.parent.mkdir(parents=True, exist_ok=True)
        if origen.suffix == ".bat":
            # cmd.exe necesita fin de línea de Windows para los saltos a etiquetas.
            texto = origen.read_text(encoding="utf-8").replace("\r\n", "\n")
            destino.write_bytes(texto.replace("\n", "\r\n").encode("utf-8"))
        else:
            shutil.copy2(origen, destino)


def preparar_python(app, zip_python):
    carpeta = app / "python"
    with zipfile.ZipFile(zip_python) as z:
        z.extractall(carpeta)
    # El ._pth reemplaza al sys.path normal: hay que sumar los paquetes y la carpeta de
    # la aplicación (manage.py y sus módulos están un nivel arriba de python\).
    pth = next(carpeta.glob("python*._pth"))
    zip_stdlib = next(carpeta.glob("python*.zip")).name
    pth.write_text(f"{zip_stdlib}\n.\nLib\\site-packages\n..\nimport site\n", encoding="utf-8")
    normales, sueltos = separar_requisitos((RAIZ / "requirements.txt").read_text(encoding="utf-8"))
    for extra, paquetes in (([], normales), (["--no-deps"], sueltos)):
        correr(
            sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
            "--no-warn-script-location", "--only-binary=:all:", "--no-compile", *extra,
            "--no-binary=proxy_tools",  # solo se publica como código fuente
            "--target", carpeta / "Lib" / "site-packages", *paquetes,
        )


NO_SE_COPIA = ("cache_pdf", "migracion", "cargas", "actualizaciones", "registro.log")


def armar_backup():
    """El .zip de datos iniciales, hecho sobre una copia de data/ para no tocar la base real."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        datos = tmp / "data"
        origen = os.environ.get("AUTOCATALOG_DATA", RAIZ / "data")
        shutil.copytree(origen, datos, ignore=shutil.ignore_patterns(*NO_SE_COPIA))
        # La clave secreta de la PC de desarrollo no viaja: se genera una nueva.
        (datos / "secret_key.txt").unlink(missing_ok=True)
        entorno = os.environ | {
            "AUTOCATALOG_DATA": str(datos),
            "AUTOCATALOG_BACKUPS": str(tmp / "backups"),
            "PYTHONIOENCODING": "utf-8",
        }
        salida = subprocess.run(
            [sys.executable, RAIZ / "manage.py", "shell", "-c", LIMPIAR_Y_RESPALDAR],
            check=True, capture_output=True, text=True, encoding="utf-8", env=entorno,
        )
        backup = Path(salida.stdout.strip().splitlines()[-1])
        ENTREGA.mkdir(exist_ok=True)
        for viejo in ENTREGA.glob("backup_*_datos-iniciales.zip"):
            viejo.unlink()
        return Path(shutil.copy2(backup, ENTREGA / backup.name))


def armar_icono(destino):
    """El mismo dibujo que panel/static/panel/icono.svg."""
    escala = 16  # se dibuja grande y se achica, para que los bordes salgan suaves
    imagen = Image.new("RGBA", (64 * escala, 64 * escala), (0, 0, 0, 0))
    dibujo = ImageDraw.Draw(imagen)

    def circulo(x, y, radio, **estilo):
        dibujo.ellipse([v * escala for v in (x - radio, y - radio, x + radio, y + radio)], **estilo)

    circulo(32, 32, 30, fill="#d62828")
    for x in (19, 45):
        circulo(x, 38, 11, outline="white", width=4 * escala)
    for tramo in (
        [(19, 38), (27, 24), (40, 24), (45, 38)], [(27, 24), (33, 38), (19, 38)],
        [(33, 38), (41, 24)], [(40, 24), (38, 19), (43, 19)], [(24, 20), (30, 20)],
    ):
        dibujo.line([(x * escala, y * escala) for x, y in tramo], fill="white", width=4 * escala, joint="curve")
        for x, y in tramo:
            circulo(x, y, 2, fill="white")
    imagen.resize((256, 256), Image.LANCZOS).save(
        destino, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)]
    )


def buscar_iscc():
    candidatos = [
        shutil.which("iscc"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 6" / "ISCC.exe",
    ]
    for candidato in candidatos:
        if candidato and Path(candidato).exists():
            return Path(candidato)
    sys.exit("No encuentro Inno Setup 6. Instalalo con: winget install JRSoftware.InnoSetup")


def armar_instalador():
    version = (RAIZ / "VERSION").read_text(encoding="utf-8").strip()
    iscc = buscar_iscc()

    paso("Preparando la carpeta de armado")
    if ARMADO.exists():
        shutil.rmtree(ARMADO)
    app = ARMADO / "app"
    app.mkdir(parents=True)
    copiar_aplicacion(app)
    armar_icono(app / "autocatalog.ico")

    paso(f"Python {VERSION_PYTHON} embebible y paquetes")
    preparar_python(app, bajar_python())

    if sobra := revisar_contenido(app):
        sys.exit("Esto no puede ir en el instalador:\n  " + "\n  ".join(sobra))

    paso("Probando la app con su propio Python")
    with tempfile.TemporaryDirectory() as tmp:
        entorno = os.environ | {
            "AUTOCATALOG_DATA": str(Path(tmp) / "data"),
            "AUTOCATALOG_BACKUPS": str(Path(tmp) / "backups"),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        correr(app / "python" / "python.exe", "-m", "escritorio", "--probar", cwd=app, env=entorno)

    paso("Instalador")
    ENTREGA.mkdir(exist_ok=True)
    correr(
        iscc, "/Qp", f"/DArmado={ARMADO}", f"/DSalida={ENTREGA}", f"/DVersion={version}",
        INSTALADOR / "autocatalog.iss",
    )
    return ENTREGA / f"AutoCatalog-Setup-{version}.exe"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--datos", action="store_true", help="arma el .zip de datos iniciales")
    archivo = armar_backup() if parser.parse_args().datos else armar_instalador()
    print(f"\nListo: {archivo}  ({archivo.stat().st_size / 1_000_000:.1f} MB)")


if __name__ == "__main__":
    main()
