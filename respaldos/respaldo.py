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
import subprocess
import sys
import tempfile
import zipfile
import zlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.db import connection, connections
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.recorder import MigrationRecorder
from django.utils import timezone

logger = logging.getLogger(__name__)

NOMBRE_BASE = "inventario.sqlite3"
NOMBRE_MANIFIESTO = "backup.json"
RE_NOMBRE = re.compile(r"^backup_(\d{4}-\d{2}-\d{2}_\d{6})_([a-z\-]+)\.zip$")
FORMATO_FECHA = "%Y-%m-%d_%H%M%S"
# Sin estas tablas, una base SQLite no es de esta aplicación.
TABLAS = {"django_migrations", "inventario_producto"}
APPS = {"inventario", "catalogos", "respaldos"}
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


def hacer_backup(motivo, carpeta=None):
    """Crea un backup y aplica la rotación. Devuelve el Backup creado."""
    if motivo not in MOTIVOS:
        raise ValueError(f"Motivo desconocido: {motivo}")
    carpeta = carpeta or carpeta_destino()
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
    except (OSError, sqlite3.Error) as e:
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


def respaldar_antes_de_migrar():
    """Al abrir una versión nueva: un backup de la base como estaba, antes de cambiarla."""
    ejecutor = MigrationExecutor(connection)
    if not ejecutor.loader.applied_migrations:
        return None  # base recién creada
    if not ejecutor.migration_plan(ejecutor.loader.graph.leaf_nodes()):
        return None
    try:
        return hacer_backup("antes-de-actualizar")
    except ErrorDeRespaldo:
        # Disco externo desconectado: mejor en esta PC que en ningún lado.
        logger.exception("Se respalda en la carpeta por defecto")
        return hacer_backup("antes-de-actualizar", settings.CARPETA_BACKUPS_POR_DEFECTO)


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
    except (RuntimeError, NotImplementedError):  # con contraseña, u otra compresión
        raise ErrorDeRespaldo("El .zip tiene contraseña o un formato que no se puede abrir.")
    except OSError as e:
        raise ErrorDeRespaldo(f"No se pudo descomprimir el backup: {e}")
    verificar_base(Path(destino) / NOMBRE_BASE)


def validar_zip(ruta_zip):
    """Falla con ErrorDeRespaldo si el archivo no se puede restaurar. No toca nada."""
    with tempfile.TemporaryDirectory(dir=settings.DATA_DIR) as tmp:
        extraer(ruta_zip, tmp)


def restaurar(ruta_zip):
    """Reemplaza la base y las fotos por las de un backup. Con la aplicación cerrada.

    Todo o nada: el backup se migra a esta versión antes de tocar los datos, y si algo no
    se puede reemplazar se vuelve atrás.
    """
    # En la carpeta de datos: mover la base entre discos distintos no es posible.
    with tempfile.TemporaryDirectory(dir=settings.DATA_DIR) as tmp:
        tmp = Path(tmp)
        extraer(ruta_zip, tmp)
        trae_clave = (tmp / "secret_key.txt").exists()
        migrar_copia(tmp)

        from .models import ConfiguracionRespaldos

        # La carpeta de backups es de esta PC: no vuelve atrás con los datos.
        conservar_carpeta(tmp / NOMBRE_BASE, ConfiguracionRespaldos.obtener().carpeta)

        # Antes de pisar nada, se respalda lo que hay ahora.
        previo = hacer_backup("antes-de-restaurar")
        connections.close_all()

        media = Path(settings.MEDIA_ROOT)
        vieja = media.with_name(media.name + "_antes_de_restaurar")
        shutil.rmtree(vieja, ignore_errors=True)
        (tmp / "media").mkdir(exist_ok=True)
        # Primero las fotos: es lo que puede tener abierto otro programa.
        try:
            if media.exists():
                media.rename(vieja)
            (tmp / "media").rename(media)
            os.replace(tmp / NOMBRE_BASE, ruta_base())
        except OSError as e:
            if vieja.exists():
                if media.exists():
                    media.rename(tmp / "media_descartada")
                vieja.rename(media)
            raise ErrorDeRespaldo(
                f"Hay un archivo en uso ({e.filename or e}). Cerrá los programas que tengan "
                "abiertas fotos o catálogos y volvé a intentar. Quedó todo como estaba."
            )
        shutil.rmtree(vieja, ignore_errors=True)

        if trae_clave:
            shutil.copy(tmp / "secret_key.txt", Path(settings.DATA_DIR) / "secret_key.txt")
    return previo


def migrar_copia(carpeta):
    """Lleva la base de esa carpeta a esta versión, en un proceso con sus propios datos."""
    r = subprocess.run(
        [sys.executable, str(settings.BASE_DIR / "manage.py"), "migrate", "--noinput", "-v0"],
        cwd=settings.BASE_DIR,
        env=os.environ | {"AUTOCATALOG_DATA": str(carpeta), "PYTHONIOENCODING": "utf-8"},
        stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if r.returncode:
        logger.error("No se pudo migrar el backup:\n%s", r.stderr)
        raise ErrorDeRespaldo("El backup no se puede adaptar a esta versión. Quedó todo como estaba.")


def conservar_carpeta(base, carpeta):
    conexion = sqlite3.connect(base)
    try:
        conexion.execute(
            "INSERT OR REPLACE INTO respaldos_configuracionrespaldos (id, carpeta) VALUES (1, ?)",
            (carpeta,),
        )
        conexion.commit()
    finally:
        conexion.close()


def verificar_base(ruta):
    """Que esté sana, que sea de esta aplicación y que no sea de una versión más nueva."""
    conexion = sqlite3.connect(ruta)
    try:
        resultado = conexion.execute("PRAGMA integrity_check").fetchone()[0]
        if resultado != "ok":
            raise ErrorDeRespaldo(f"La base del backup está dañada: {resultado}")
        tablas = {t for t, in conexion.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not TABLAS <= tablas:
            raise ErrorDeRespaldo("El archivo no es un backup del inventario.")
        aplicadas = set(conexion.execute("SELECT app, name FROM django_migrations"))
    except sqlite3.DatabaseError as e:
        raise ErrorDeRespaldo(f"La base del backup está dañada: {e}")
    finally:
        conexion.close()
    conocidas = set(MigrationLoader(None).disk_migrations)
    if any(m[0] in APPS and m not in conocidas for m in aplicadas):
        raise ErrorDeRespaldo("El backup es de una versión más nueva. Actualizá la aplicación y volvé a intentar.")
