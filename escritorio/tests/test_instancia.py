import subprocess
import sys
import unittest

from django.conf import settings

from escritorio import instancia, ventana

PRUEBA = "import sys; from escritorio import instancia; sys.exit(3 if instancia.tomar('AutoCatalogPrueba') else 4)"


class PruebaInstancia(unittest.TestCase):
    def test_una_sola_a_la_vez(self):
        self.assertTrue(instancia.tomar("AutoCatalogPrueba"))
        self.assertEqual(subprocess.run([sys.executable, "-c", PRUEBA]).returncode, 4)
        instancia.soltar()
        self.assertEqual(subprocess.run([sys.executable, "-c", PRUEBA]).returncode, 3)

    def test_se_nota_si_el_instalador_esta_trabajando(self):
        nombre = "AutoCatalog-prueba-instalador"
        self.assertFalse(instancia.existe(nombre))
        self.assertTrue(instancia.tomar(nombre))
        self.addCleanup(instancia.soltar)
        self.assertTrue(instancia.existe(nombre))

    def test_los_nombres_coinciden_con_el_instalador(self):
        iss = (settings.BASE_DIR / "instalador" / "autocatalog.iss").read_text(encoding="utf-8-sig")
        self.assertIn(f'#define Mutex "{instancia.NOMBRE}"', iss)
        self.assertIn(f"SetupMutex={instancia.INSTALADOR}", iss)
        self.assertIn("--recien-instalada", iss)

    def test_el_icono_es_el_que_arma_el_instalador(self):
        armar = (settings.BASE_DIR / "instalador" / "armar.py").read_text(encoding="utf-8")
        self.assertIn(f'"{ventana.ICONO}"', armar)
