"""Actualización automática desde GitHub Releases.

Se busca la última versión publicada, se baja el instalador a data/actualizaciones/ y se
verifica con SHA256SUMS.txt. Se instala con la app ya cerrada y después de un backup.
"""

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path

from django.conf import settings

from respaldos.respaldo import ErrorDeRespaldo, hacer_backup

logger = logging.getLogger(__name__)

API = "https://api.github.com/repos/Portafolio-Cristhian-Rossi/auto-catalog/releases/latest"
SUMAS = "SHA256SUMS.txt"
ESPERA = 20  # segundos sin respuesta
PRIMERA_BUSQUEDA = 10
CADA = 6 * 60 * 60
INTENTOS = 2  # si instalar falla, no se reintenta en cada cierre

_bajando = threading.Lock()


class ErrorDeActualizacion(Exception):
    pass


@dataclass(frozen=True)
class Version:
    numero: str
    url_instalador: str
    url_sumas: str


def api():
    """AUTOCATALOG_UPDATE_API sirve para probar contra un servidor falso."""
    return os.environ.get("AUTOCATALOG_UPDATE_API", API)


def habilitado():
    """En la PC de desarrollo no se actualiza: solo la app instalada (o una prueba)."""
    instalada = (settings.BASE_DIR / "python" / "pythonw.exe").exists()
    return instalada or "AUTOCATALOG_UPDATE_API" in os.environ


def nombre_instalador(numero):
    return f"AutoCatalog-Setup-{numero}.exe"


def carpeta():
    return Path(settings.DATA_DIR) / "actualizaciones"


def _partes(numero):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", numero.strip())
    return tuple(map(int, m.groups())) if m else None


def _es_mayor(numero, que):
    a, b = _partes(numero), _partes(que)
    return bool(a and b and a > b)


def _abrir(url):
    pedido = urllib.request.Request(url, headers={"User-Agent": "autocatalog-escritorio"})
    return urllib.request.urlopen(pedido, timeout=ESPERA)


def consultar(url, actual):
    """La versión publicada si es más nueva que la actual, o None. Falla si no hay internet."""
    try:
        with _abrir(url) as r:
            datos = json.load(r)
        numero = datos["tag_name"].removeprefix("v")
        archivos = {a["name"]: a["browser_download_url"] for a in datos["assets"]}
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError) as e:
        raise ErrorDeActualizacion(f"No se pudo consultar la última versión: {e}") from e
    if not _es_mayor(numero, actual):
        return None
    if nombre_instalador(numero) not in archivos or SUMAS not in archivos:
        return None  # publicada a medias
    return Version(numero, archivos[nombre_instalador(numero)], archivos[SUMAS])


def buscar(url, actual):
    try:
        return consultar(url, actual)
    except ErrorDeActualizacion as e:
        logger.info("%s", e)
        return None


def _suma_publicada(version):
    with _abrir(version.url_sumas) as r:
        for linea in r.read().decode("utf-8").splitlines():
            suma, _, nombre = linea.partition(" ")
            if nombre.strip().lstrip("*") == nombre_instalador(version.numero):
                return suma.lower()
    raise ErrorDeActualizacion("La versión publicada no trae la suma del instalador.")


def _suma_de(ruta):
    with open(ruta, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def bajar(version):
    """Baja el instalador. Queda "listo" recién con la descarga completa y verificada."""
    destino = carpeta() / nombre_instalador(version.numero)
    parcial = destino.with_suffix(".parcial")
    try:
        carpeta().mkdir(parents=True, exist_ok=True)
        suma = _suma_publicada(version)
        with _abrir(version.url_instalador) as r, open(parcial, "wb") as f:
            shutil.copyfileobj(r, f)
        if _suma_de(parcial) != suma:
            raise ErrorDeActualizacion("El instalador llegó incompleto o dañado.")
        os.replace(parcial, destino)
        _guardar_estado({"version": version.numero, "suma": suma, "intentos": 0})
    except (OSError, HTTPException, ValueError) as e:
        raise ErrorDeActualizacion(f"No se pudo bajar la versión {version.numero}: {e}") from e
    finally:
        parcial.unlink(missing_ok=True)
    return destino


def _estado():
    try:
        estado = json.loads((carpeta() / "estado.json").read_text(encoding="utf-8"))
        return estado if {"version", "suma", "intentos"} <= set(estado) else None
    except (OSError, ValueError, TypeError):
        return None


def _guardar_estado(estado):
    (carpeta() / "estado.json").write_text(json.dumps(estado), encoding="utf-8")


def _bajada(estado):
    """El instalador bajado que corresponde al estado, si sirve para algo."""
    if not estado or not _es_mayor(estado["version"], settings.VERSION):
        return None
    ruta = carpeta() / nombre_instalador(estado["version"])
    return ruta if ruta.exists() else None


def lista():
    """El número de la versión bajada y lista para instalar, o None."""
    estado = _estado()
    if _bajada(estado) and estado["intentos"] < INTENTOS:
        return estado["version"]
    return None


def limpiar():
    """Al abrir: borra lo que ya se instaló o quedó de una descarga cortada."""
    if not _bajada(_estado()):
        shutil.rmtree(carpeta(), ignore_errors=True)


def buscar_y_bajar():
    """Una pasada completa. Falla con ErrorDeActualizacion; devuelve qué contarle al usuario."""
    with _bajando:
        version = consultar(api(), settings.VERSION)
        if version is None:
            return "Tenés la última versión."
        estado = _estado()
        if not (_bajada(estado) and estado["version"] == version.numero):
            bajar(version)
        if lista():
            return f"La versión {version.numero} está lista para instalar."
        return (
            f"La versión {version.numero} no se pudo instalar sola. Bajala de la página del "
            "proyecto e instalala encima: los datos se conservan."
        )


def vigilar():
    """Busca al rato de abrir y después cada 6 horas, en segundo plano."""
    if not habilitado():
        return

    def bucle():
        time.sleep(PRIMERA_BUSQUEDA)
        while True:
            try:
                logger.info("%s", buscar_y_bajar())
            except ErrorDeActualizacion as e:
                logger.info("%s", e)
            except Exception:
                logger.exception("Falló la búsqueda de actualizaciones")
            time.sleep(CADA)

    threading.Thread(target=bucle, daemon=True).start()


def instalar(reabrir):
    """Lanza el instalador, que espera a que la app termine de cerrarse. True si lo lanzó."""
    if not lista():
        return False
    estado = _estado()
    ruta = _bajada(estado)
    if _suma_de(ruta) != estado["suma"]:
        logger.error("El instalador bajado cambió: se descarta")
        shutil.rmtree(carpeta(), ignore_errors=True)
        return False
    try:
        hacer_backup("antes-de-actualizar")
    except ErrorDeRespaldo:
        logger.exception("No se actualiza sin un backup previo")
        return False
    _guardar_estado(estado | {"intentos": estado["intentos"] + 1})
    comando = [str(ruta), "/SUPPRESSMSGBOXES", "/NORESTART"]
    if reabrir:
        # Alguien está esperando: /SILENT muestra la barra de progreso. Sin Cancelar,
        # porque a esa altura el código viejo ya se borró.
        comando += ["/SILENT", "/NOCANCEL", "/REABRIR=1"]
    else:
        comando.append("/VERYSILENT")
    try:
        subprocess.Popen(comando, close_fds=True)
    except OSError:
        logger.exception("No se pudo abrir el instalador")
        return False
    return True
