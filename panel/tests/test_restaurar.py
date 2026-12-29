import zipfile
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from escritorio import pendientes
from panel.views import marca_bienvenida
from respaldos import respaldo

from .base import PruebaPanel, crear_producto


class Bienvenida(TestCase):
    def test_primera_vez_y_despues_no(self):
        self.addCleanup(marca_bienvenida().unlink, missing_ok=True)
        self.assertRedirects(self.client.get("/"), reverse("panel:bienvenida"))
        self.assertRedirects(self.client.post(reverse("panel:empezar_vacio")), "/")

    def test_con_productos_no_aparece(self):
        crear_producto()
        self.assertEqual(self.client.get("/").status_code, 200)


class Restaurar(PruebaPanel):
    def subir(self, contenido, nombre="datos.zip"):
        return self.client.post(
            reverse("panel:cargar_datos"), {"archivo": SimpleUploadedFile(nombre, contenido)}, follow=True
        )

    def test_archivo_que_no_es_backup_no_toca_nada(self):
        self.assertContains(self.subir(b"hola"), "no es un .zip")
        self.assertFalse(pendientes.hay())
        self.assertEqual(list((Path(settings.DATA_DIR) / "cargas").glob("*")), [])

    def test_zip_cualquiera_se_rechaza(self):
        ruta = Path(settings.DATA_DIR) / "otro.zip"
        self.addCleanup(ruta.unlink)
        with zipfile.ZipFile(ruta, "w") as z:
            z.writestr("foto.txt", "x")
        self.assertContains(self.subir(ruta.read_bytes()), "no es un backup")
        self.assertFalse(pendientes.hay())

    def test_sin_archivo(self):
        self.assertContains(self.client.post(reverse("panel:cargar_datos"), follow=True), "Elegí el archivo")

    def test_solo_backups_de_la_lista(self):
        self.assertEqual(self.client.post(reverse("panel:restaurar", args=["otro.zip"])).status_code, 404)
        self.assertEqual(self.client.get(reverse("panel:restaurar", args=["otro.zip"])).status_code, 405)

    def test_restaurar_uno_de_la_lista_lo_deja_anotado(self):
        carpeta = respaldo.carpeta_destino()
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / "backup_2026-01-02_030405_manual.zip"
        self.addCleanup(ruta.unlink)
        import sqlite3

        base = Path(settings.DATA_DIR) / "chica.sqlite3"
        conexion = sqlite3.connect(base)
        conexion.execute("CREATE TABLE django_migrations (app TEXT, name TEXT)")
        conexion.execute("CREATE TABLE inventario_producto (id INTEGER)")
        conexion.commit()
        conexion.close()
        self.addCleanup(base.unlink)
        with zipfile.ZipFile(ruta, "w") as z:
            z.write(base, respaldo.NOMBRE_BASE)
        r = self.client.post(reverse("panel:restaurar", args=[ruta.name]), follow=True)
        self.assertContains(r, "Cerrá la aplicación y volvé a abrirla")  # sin ventana no reinicia sola
        self.assertTrue(pendientes.hay())

    def test_el_resultado_se_cuenta_una_vez(self):
        pendientes.dejar_aviso(pendientes.Resultado(True, "Datos cargados."))
        self.assertContains(self.client.get("/"), "Datos cargados.")
        self.assertNotContains(self.client.get("/"), "Datos cargados.")
