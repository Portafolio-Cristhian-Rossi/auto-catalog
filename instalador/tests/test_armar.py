import tempfile
from pathlib import Path
from unittest import TestCase

from instalador import armar


class Contenido(TestCase):
    """El instalador es público: no puede llevar datos de nadie."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Path(tmp.name)
        self.crear("manage.py")
        self.crear("inventario/models.py")
        # Una carpeta "data" de un paquete de Python no son datos del negocio.
        self.crear("python/Lib/site-packages/paquete/data/x.json")

    def crear(self, ruta):
        archivo = self.app / ruta
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.touch()

    def test_limpio(self):
        self.assertEqual(armar.revisar_contenido(self.app), [])

    def test_encuentra_lo_que_no_va(self):
        for ruta in (
            "db.sqlite3", "otra/secret_key.txt", "datos-iniciales.zip",
            "x/backup_2026-01-01_manual.zip", "data/algo.txt", "backups/algo.txt",
            "local/notas.md", "Manual de usuario.pdf",
        ):
            with self.subTest(ruta=ruta):
                self.crear(ruta)
                self.assertEqual(len(armar.revisar_contenido(self.app)), 1)
                (self.app / ruta).unlink()
                if (self.app / ruta).parent != self.app:
                    (self.app / ruta).parent.rmdir()

    def test_que_archivos_viajan(self):
        self.assertTrue(armar.viaja("panel/views.py"))
        self.assertTrue(armar.viaja("LICENSE"))
        for ruta in ("instalador/armar.py", ".github/workflows/ci.yml", ".gitignore",
                     "panel/tests/base.py", "docs/x.md"):
            self.assertFalse(armar.viaja(ruta), ruta)

    def test_dependencias_de_pymupdf_que_no_se_usan(self):
        normales, sueltos = armar.separar_requisitos("Django==1\n# nota\nPyMuPDF==2.3\n\nPillow==2\n")
        self.assertEqual(normales, ["Django==1", "Pillow==2"])
        self.assertEqual(sueltos, ["PyMuPDF==2.3"])
