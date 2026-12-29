import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import TestCase

from escritorio import pendientes

IDA_Y_VUELTA = """
import django; django.setup()
from django.core.management import call_command
from django.db import connections
from django.contrib.auth.models import User
from inventario.models import Producto, TipoPieza
from respaldos import respaldo
from escritorio import pendientes
call_command("migrate", verbosity=0)
Producto.objects.create(codigo="A-1", nombre="Prueba", tipo_pieza=TipoPieza.objects.first())
backup = respaldo.hacer_backup("manual")
Producto.objects.all().delete()
pendientes.anotar_restauracion(backup.ruta)
connections.close_all()
resultado = pendientes.ejecutar()
assert resultado.ok, resultado.texto
assert Producto.objects.get().codigo == "A-1"
assert not pendientes.hay()
assert backup.ruta.exists(), "un backup de la carpeta no se borra al restaurarlo"
print("bien")
"""


class PruebaPendientes(TestCase):
    def test_sin_nada_pendiente(self):
        self.assertIsNone(pendientes.ejecutar())

    def test_lo_que_falla_se_descarta(self):
        pendientes.anotar_restauracion(Path("no-existe.zip"))
        resultado = pendientes.ejecutar()
        self.assertFalse(resultado.ok)
        self.assertIn("No existe", resultado.texto)
        self.assertFalse(pendientes.hay())

    def test_anotacion_ilegible_no_impide_abrir(self):
        pendientes.archivo().write_text("{roto", encoding="utf-8")
        self.assertFalse(pendientes.ejecutar().ok)
        self.assertFalse(pendientes.hay())

    def test_ida_y_vuelta(self):
        with tempfile.TemporaryDirectory() as tmp:
            entorno = os.environ | {
                "AUTOCATALOG_DATA": str(Path(tmp) / "data"),
                "AUTOCATALOG_BACKUPS": str(Path(tmp) / "backups"),
                "DJANGO_SETTINGS_MODULE": "config.settings",
            }
            r = subprocess.run([sys.executable, "-c", IDA_Y_VUELTA], cwd=settings.BASE_DIR,
                               env=entorno, capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "bien", r.stderr)
