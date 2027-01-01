"""Restaurar de verdad, con la base en archivo: cada caso corre en un proceso aparte."""

import os
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

from respaldos import respaldo

COMUN = """
import os, sqlite3, zipfile
from pathlib import Path
import django; django.setup()
from django.conf import settings
from django.core.management import call_command
from django.db import connections
from inventario.models import Producto, TipoPieza
from respaldos import respaldo
from respaldos.models import ConfiguracionRespaldos
from escritorio import pendientes, ventana
def crear(codigo): Producto.objects.create(codigo=codigo, nombre=codigo, tipo_pieza=TipoPieza.objects.first())
def codigos(): return sorted(Producto.objects.values_list("codigo", flat=True))
def restaurar(ruta):
    pendientes.anotar_restauracion(ruta)
    connections.close_all()
    return pendientes.ejecutar()
def zip_con(base, nombre="x.zip"):
    ruta = Path(settings.DATA_DIR) / nombre
    with zipfile.ZipFile(ruta, "w") as z: z.writestr("inventario.sqlite3", base)
    return ruta
foto = Path(settings.MEDIA_ROOT) / "productos" / "foto.txt"
"""


# Una base de antes de los dibujos de la bici, con sus recuadros.
VERSION_VIEJA = """
for app in ("inventario", "respaldos", "sessions", "admin"): call_command("migrate", app, verbosity=0)
call_command("migrate", "catalogos", "0004", verbosity=0)
"""


class Restaurar(SimpleTestCase):
    def correr(self, codigo, preparar="call_command('migrate', verbosity=0)\n"):
        with tempfile.TemporaryDirectory() as tmp:
            entorno = os.environ | {
                "AUTOCATALOG_DATA": str(Path(tmp) / "data"),
                "AUTOCATALOG_BACKUPS": str(Path(tmp) / "backups"),
                "DJANGO_SETTINGS_MODULE": "config.settings",
                "PYTHONIOENCODING": "utf-8",
            }
            r = subprocess.run([sys.executable, "-c", COMUN + preparar + codigo + "\nprint('bien')"],
                               cwd=settings.BASE_DIR, env=entorno, capture_output=True, encoding="utf-8")
        self.assertEqual(r.stdout.strip().splitlines()[-1:], ["bien"], r.stdout + r.stderr)

    def test_lo_que_no_es_del_inventario_se_rechaza_y_no_cambia_nada(self):
        self.correr("""
crear("A")
ajena = Path(settings.DATA_DIR) / "ajena.db"
c = sqlite3.connect(ajena); c.execute("create table inventario_marca (id int)"); c.commit(); c.close()
nueva = Path(settings.DATA_DIR) / "nueva.db"
respaldo.copiar_base(respaldo.ruta_base(), nueva)
c = sqlite3.connect(nueva)
c.execute("insert into django_migrations (app, name, applied) values ('inventario', '9999_futura', '2030-01-01')")
c.commit(); c.close()
for base, dice in ((b"", "no es un backup"), (ajena.read_bytes(), "no es un backup"), (nueva.read_bytes(), "más nueva")):
    r = restaurar(zip_con(base))
    assert not r.ok and dice in r.texto, r.texto
    assert codigos() == ["A"]
ventana.preparar()
""")

    def test_si_la_migracion_falla_queda_todo_como_estaba(self):
        self.correr("""
crear("A")
rota = Path(settings.DATA_DIR) / "rota.db"
respaldo.copiar_base(respaldo.ruta_base(), rota)
c = sqlite3.connect(rota)
c.execute("delete from django_migrations where app = 'catalogos'"); c.commit(); c.close()
r = restaurar(zip_con(rota.read_bytes()))
assert not r.ok, r.texto
assert codigos() == ["A"]
ventana.preparar()
""")

    def test_con_una_foto_abierta_no_cambia_nada(self):
        self.correr("""
foto.parent.mkdir(parents=True, exist_ok=True); foto.write_text("vieja")
crear("A"); backup = respaldo.hacer_backup("manual")
crear("B"); foto.write_text("nueva")
with open(foto):
    r = restaurar(backup.ruta)
assert not r.ok, r.texto
assert codigos() == ["A", "B"] and foto.read_text() == "nueva"
r = restaurar(backup.ruta)
assert r.ok, r.texto
assert codigos() == ["A"] and foto.read_text() == "vieja"
""")

    def test_backup_viejo_se_migra_y_conserva_la_carpeta_elegida(self):
        self.correr("""
crear("A"); backup = respaldo.hacer_backup("manual")
call_command("migrate", verbosity=0)
otra = Path(settings.DATA_DIR) / "otra"
ConfiguracionRespaldos.objects.update_or_create(pk=1, defaults={"carpeta": str(otra)})
crear("B")
r = restaurar(backup.ruta)
assert r.ok and str(otra) in r.texto, r.texto
from catalogos.models import DisenoCatalogo
assert codigos() == ["A"] and DisenoCatalogo.obtener().nombre_negocio
assert DisenoCatalogo.obtener().dibujo.puntos.exists()
assert ConfiguracionRespaldos.obtener().carpeta == str(otra)
assert [b.motivo for b in respaldo.listar()] == ["antes-de-restaurar"]
""", preparar=VERSION_VIEJA)

    def test_al_abrir_una_version_nueva_se_respalda_antes_de_migrar(self):
        self.correr("""
ventana.preparar(); ventana.preparar()
assert [b.motivo for b in respaldo.listar()].count("antes-de-actualizar") == 1
""", preparar=VERSION_VIEJA)

    def test_la_primera_vez_no_hay_nada_que_respaldar(self):
        self.correr("""
ventana.preparar()
assert "antes-de-actualizar" not in [b.motivo for b in respaldo.listar()]
""", preparar="")


class Errores(SimpleTestCase):
    databases = {"default"}

    def test_zip_con_contrasena(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "x.zip"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("inventario.sqlite3", b"x")
            datos = bytearray(ruta.read_bytes())
            datos[6] |= 1  # marca de cifrado en el encabezado local y en el índice
            datos[datos.index(b"PK\x01\x02") + 8] |= 1
            ruta.write_bytes(datos)
            with self.assertRaises(respaldo.ErrorDeRespaldo):
                respaldo.validar_zip(ruta)

    def test_error_de_sqlite_al_respaldar(self):
        with mock.patch.object(respaldo, "copiar_base", side_effect=sqlite3.OperationalError("disk full")):
            with self.assertRaises(respaldo.ErrorDeRespaldo):
                respaldo.hacer_backup("manual")
