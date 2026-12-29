import subprocess
import sys
import unittest

from escritorio import instancia

PRUEBA = "import sys; from escritorio import instancia; sys.exit(3 if instancia.tomar('AutoCatalogPrueba') else 4)"


class PruebaInstancia(unittest.TestCase):
    def test_una_sola_a_la_vez(self):
        self.assertTrue(instancia.tomar("AutoCatalogPrueba"))
        self.assertEqual(subprocess.run([sys.executable, "-c", PRUEBA]).returncode, 4)
        instancia.soltar()
        self.assertEqual(subprocess.run([sys.executable, "-c", PRUEBA]).returncode, 3)
