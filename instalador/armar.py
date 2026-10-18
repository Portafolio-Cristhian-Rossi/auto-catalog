"""Arma lo que se le entrega al cliente, en la carpeta entrega/:

- Instalar AutoCatalog.exe: la aplicación con su propio Python, sin nada que bajar.
- backup_..._datos-iniciales.zip: los productos, fotos y el último catálogo de cada tipo,
  sin usuarios. El instalador lo trae adentro y iniciar.bat lo carga la primera vez.
- Manual de usuario.pdf: hay que dejarlo ahí antes de armar (se exporta del documento).

Uso, desde la carpeta del proyecto:

    .venv\\Scripts\\python instalador\\armar.py

Necesita Inno Setup 6 (winget install JRSoftware.InnoSetup) e internet la primera vez,
para bajar el Python embebible de python.org.
"""

import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parent.parent
INSTALADOR = RAIZ / "instalador"
ARMADO = INSTALADOR / "armado"
CACHE = INSTALADOR / "cache"
ENTREGA = RAIZ / "entrega"
MANUAL = ENTREGA / "Manual de usuario.pdf"

# Tiene que ser la misma versión que el .venv, para que los paquetes compilados sirvan.
VERSION_PYTHON = platform.python_version()
URL_PYTHON = (
    f"https://www.python.org/ftp/python/{VERSION_PYTHON}/"
    f"python-{VERSION_PYTHON}-embed-amd64.zip"
)

# Qué del repositorio no viaja al cliente.
NO_SE_ENTREGA = ("instalador/", "scripts/", ".git")

# Se corre con `manage.py shell` sobre una copia de data/: deja el último catálogo de
# cada tipo (y borra los PDF sueltos de catálogos que ya no están), borra los usuarios
# (el dueño elige el suyo al abrir) y hace el backup.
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


def copiar_aplicacion(app):
    # Lo versionado y lo nuevo todavía sin commitear; nada de lo que ignora .gitignore.
    archivos = subprocess.run(
        ["git", "-C", RAIZ, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        check=True, capture_output=True, text=True, encoding="utf-8",
    ).stdout.split("\0")
    archivos = [a for a in archivos if a and (RAIZ / a).is_file()]
    for relativo in archivos:
        if relativo.startswith(NO_SE_ENTREGA):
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
    correr(
        sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
        "--no-warn-script-location", "--only-binary=:all:", "--no-compile",
        "--target", carpeta / "Lib" / "site-packages",
        "-r", RAIZ / "requirements.txt",
    )


def armar_backup():
    """Backup de entrega, hecho sobre una copia de data/ para no tocar la base real."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        datos = tmp / "data"
        shutil.copytree(RAIZ / "data", datos, ignore=shutil.ignore_patterns("cache_pdf"))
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
    lado = 256
    imagen = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    dibujo = ImageDraw.Draw(imagen)
    dibujo.ellipse((8, 8, lado - 8, lado - 8), fill=(214, 40, 40, 255))
    fuente = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 170)
    dibujo.text((lado / 2, lado / 2 + 6), "M", font=fuente, fill="white", anchor="mm")
    imagen.save(destino, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)])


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


def main():
    if not MANUAL.exists():
        sys.exit(f"Falta el manual: exportalo a PDF y guardalo como {MANUAL}")
    iscc = buscar_iscc()

    paso("Preparando la carpeta de armado")
    if ARMADO.exists():
        shutil.rmtree(ARMADO)
    app = ARMADO / "app"
    app.mkdir(parents=True)
    copiar_aplicacion(app)
    shutil.copy2(MANUAL, app / MANUAL.name)
    armar_icono(app / "inventario.ico")

    paso(f"Python {VERSION_PYTHON} embebible y paquetes")
    preparar_python(app, bajar_python())

    paso("Backup con los datos de entrega")
    backup = armar_backup()
    shutil.copy2(backup, app / "datos-iniciales.zip")
    print(backup)

    paso("Instalador")
    correr(
        iscc, "/Qp",
        f"/DArmado={ARMADO}", f"/DSalida={ENTREGA}", f"/DVersion={date.today():%Y.%m.%d}",
        INSTALADOR / "inventario.iss",
    )
    print(f"\nListo. En {ENTREGA}:")
    for archivo in sorted(ENTREGA.iterdir()):
        if archivo.is_file():
            print(f"  {archivo.name}  ({archivo.stat().st_size / 1_000_000:.1f} MB)")


if __name__ == "__main__":
    main()
