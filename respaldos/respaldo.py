"""Backups del inventario: base de datos + fotos + catálogos emitidos, en un .zip con fecha.

La base se copia con la API de backup de SQLite, que da una copia consistente aunque la
aplicación esté abierta. Restaurar, en cambio, necesita la aplicación cerrada: en Windows
no se puede reemplazar un archivo que otro proceso tiene abierto.
"""

import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
import zlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.db import connections
from django.db.migrations.recorder import MigrationRecorder
from django.utils import timezone

logger = logging.getLogger(__name__)

NOMBRE_BASE = "inventario.sqlite3"
NOMBRE_MANIFIESTO = "backup.json"
RE_NOMBRE = re.compile(r"^backup_(\d{4}-\d{2}-\d{2}_\d{6})_([a-z\-]+)\.zip$")
FORMATO_FECHA = "%Y-%m-%d_%H%M%S"
# Carpetas de data/media que no se respaldan porque se regeneran solas.
MEDIA_EXCLUIDA = {"cache_pdf"}
# Ya vienen comprimidos: comprimirlos de nuevo solo gasta tiempo.
SIN_COMPRIMIR = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".zip"}

MOTIVOS = {
    "diario": "diario",
    "manual": "manual",
    "antes-de-importar": "antes de importar",
    "antes-de-generar": "antes de generar un catálogo",
    "antes-de-restaurar": "antes de restaurar",
    "antes-de-actualizar": "antes de actualizar",
    # El .zip que se entrega aparte: se carga desde la pantalla de bienvenida.
    "datos-iniciales": "datos iniciales",
}


class ErrorDeRespaldo(Exception):
    pass


@dataclass(frozen=True)
class Backup:
    ruta: Path
    fecha: datetime
    motivo: str

    @property
    def motivo_legible(self):
        return MOTIVOS.get(self.motivo, self.motivo)

    @property
    def tamano_mb(self):
        return self.ruta.stat().st_size / 1_000_000


def carpeta_destino():
    from .models import ConfiguracionRespaldos

    return ConfiguracionRespaldos.obtener().carpeta_destino


def ruta_base():
    return Path(settings.DATABASES["default"]["NAME"])


def hacer_backup(motivo):
    """Crea un backup y aplica la rotación. Devuelve el Backup creado."""
    if motivo not in MOTIVOS:
        raise ValueError(f"Motivo desconocido: {motivo}")
    carpeta = carpeta_destino()
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ErrorDeRespaldo(f"No se puede usar la carpeta de backups {carpeta}: {e.strerror}")

    ahora = timezone.localtime()
    destino = carpeta / f"backup_{ahora:{FORMATO_FECHA}}_{motivo}.zip"
    parcial = destino.with_suffix(".zip.parcial")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            copia = Path(tmp) / NOMBRE_BASE
            copiar_base(ruta_base(), copia)
            with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(copia, NOMBRE_BASE)
                clave = Path(settings.DATA_DIR) / "secret_key.txt"
                if clave.exists():
                    z.write(clave, clave.name)
                for archivo in archivos_media():
                    relativo = archivo.relative_to(settings.MEDIA_ROOT).as_posix()
                    tipo = (
                        zipfile.ZIP_STORED
                        if archivo.suffix.lower() in SIN_COMPRIMIR
                        else zipfile.ZIP_DEFLATED
                    )
                    z.write(archivo, f"media/{relativo}", compress_type=tipo)
                z.writestr(NOMBRE_MANIFIESTO, json.dumps(manifiesto(ahora, motivo), indent=2))
        # Recién completo se le pone el nombre final: un corte a mitad no deja un .zip roto.
        os.replace(parcial, destino)
    except OSError as e:
        parcial.unlink(missing_ok=True)
        raise ErrorDeRespaldo(f"No se pudo escribir el backup en {carpeta}: {e}") from e

    backup = Backup(destino, ahora.replace(tzinfo=None, microsecond=0), motivo)
    rotar(carpeta, conservar=backup)
    logger.info("Backup %s creado (%.1f MB)", destino.name, backup.tamano_mb)
    return backup


def copiar_base(origen, destino):
    fuente = sqlite3.connect(origen)
    copia = sqlite3.connect(destino)
    try:
        fuente.backup(copia)
    finally:
        copia.close()
        fuente.close()


def archivos_media():
    media = Path(settings.MEDIA_ROOT)
    if not media.exists():
        return []
    return [
        a
        for a in sorted(media.rglob("*"))
        if a.is_file() and a.relative_to(media).parts[0] not in MEDIA_EXCLUIDA
    ]


def manifiesto(ahora, motivo):
    from inventario.models import Producto

    # La última migración de cada app: dice con qué versión del programa se hizo.
    migraciones = {}
    for m in MigrationRecorder.Migration.objects.order_by("app", "name"):
        migraciones[m.app] = m.name
    return {
        "fecha": ahora.isoformat(),
        "motivo": motivo,
        "productos": Producto.objects.count(),
        "migraciones": migraciones,
    }


def listar(carpeta=None):
    """Backups de la carpeta, del más nuevo al más viejo."""
    carpeta = carpeta or carpeta_destino()
    if not carpeta.exists():
        return []
    backups = []
    for ruta in carpeta.glob("backup_*.zip"):
        if m := RE_NOMBRE.match(ruta.name):
            backups.append(Backup(ruta, datetime.strptime(m.group(1), FORMATO_FECHA), m.group(2)))
    return sorted(backups, key=lambda b: b.fecha, reverse=True)


def a_conservar(backups, ahora):
    """Qué backups sobreviven a la rotación."""
    conservar = {
        b for b in backups if ahora - b.fecha < timedelta(days=settings.BACKUPS_CONSERVAR_TODO_DIAS)
    }
    # Como la lista va del más nuevo al más viejo, el primero de cada grupo es el último.
    por_dia, por_semana = {}, {}
    for b in backups:
        por_dia.setdefault(b.fecha.date(), b)
        por_semana.setdefault(b.fecha.isocalendar()[:2], b)
    conservar.update(list(por_dia.values())[: settings.BACKUPS_DIARIOS])
    conservar.update(list(por_semana.values())[: settings.BACKUPS_SEMANALES])
    return conservar


def rotar(carpeta, conservar=None):
    backups = listar(carpeta)
    ahora = timezone.localtime().replace(tzinfo=None)
    quedan = a_conservar(backups, ahora)
    if conservar:
        quedan.add(conservar)
    for b in backups:
        if b not in quedan:
            b.ruta.unlink(missing_ok=True)
            logger.info("Backup %s borrado por rotación", b.ruta.name)


def ultimo():
    backups = listar()
    return backups[0] if backups else None


def respaldo_diario():
    """Hace el backup del día si todavía no hay ninguno de hoy."""
    actual = ultimo()
    if actual and actual.fecha.date() == timezone.localdate():
        return None
    return hacer_backup("diario")


def extraer(ruta_zip, destino):
    """Descomprime un backup en destino, comprobando que lo sea y que la base esté sana."""
    ruta_zip = Path(ruta_zip)
    if not ruta_zip.exists():
        raise ErrorDeRespaldo(f"No existe {ruta_zip}")
    try:
        with zipfile.ZipFile(ruta_zip) as z:
            if NOMBRE_BASE not in z.namelist():
                raise ErrorDeRespaldo("El archivo no es un backup del inventario.")
            z.extractall(destino)
    except (zipfile.BadZipFile, zlib.error):
        raise ErrorDeRespaldo("El archivo está dañado o no es un .zip.")
    except OSError as e:
        raise ErrorDeRespaldo(f"No se pudo descomprimir el backup: {e}")
    verificar_base(Path(destino) / NOMBRE_BASE)


def validar_zip(ruta_zip):
    """Falla con ErrorDeRespaldo si el archivo no se puede restaurar. No toca nada."""
    with tempfile.TemporaryDirectory(dir=settings.DATA_DIR) as tmp:
        extraer(ruta_zip, tmp)


def restaurar(ruta_zip):
    """Reemplaza la base y las fotos por las de un backup. Con la aplicación cerrada."""
    # En la carpeta de datos: mover la base entre discos distintos no es posible.
    with tempfile.TemporaryDirectory(dir=settings.DATA_DIR) as tmp:
        tmp = Path(tmp)
        extraer(ruta_zip, tmp)

        # Antes de pisar nada, se respalda lo que hay ahora.
        previo = hacer_backup("antes-de-restaurar")
        connections.close_all()

        destino_base = ruta_base()
        try:
            os.replace(tmp / NOMBRE_BASE, destino_base)
        except PermissionError:
            raise ErrorDeRespaldo(
                "La base está en uso. Cerrá la aplicación y volvé a intentar."
            )

        media = Path(settings.MEDIA_ROOT)
        vieja = media.with_name(media.name + "_antes_de_restaurar")
        try:
            if media.exists():
                shutil.rmtree(vieja, ignore_errors=True)
                media.rename(vieja)
            if (tmp / "media").exists():
                shutil.move(tmp / "media", media)
            else:
                media.mkdir(parents=True)
        except OSError as e:
            raise ErrorDeRespaldo(
                f"La base se restauró, pero las fotos no ({e}). Cerrá todo lo que tenga "
                f"abierta la carpeta {media} y volvé a restaurar el mismo backup."
            )
        shutil.rmtree(vieja, ignore_errors=True)

        if (tmp / "secret_key.txt").exists():
            shutil.copy(tmp / "secret_key.txt", Path(settings.DATA_DIR) / "secret_key.txt")
    return previo


def verificar_base(ruta):
    conexion = sqlite3.connect(ruta)
    try:
        resultado = conexion.execute("PRAGMA integrity_check").fetchone()[0]
    except sqlite3.DatabaseError as e:
        raise ErrorDeRespaldo(f"La base del backup está dañada: {e}")
    finally:
        conexion.close()
    if resultado != "ok":
        raise ErrorDeRespaldo(f"La base del backup está dañada: {resultado}")
