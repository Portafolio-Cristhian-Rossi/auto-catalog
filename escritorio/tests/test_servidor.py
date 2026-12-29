import urllib.request

from django.test import SimpleTestCase

from escritorio.servidor import Servidor


class PruebaServidor(SimpleTestCase):
    def test_responde_solo_en_local_y_en_puertos_distintos(self):
        uno, dos = Servidor(), Servidor()
        self.addCleanup(uno.detener)
        self.addCleanup(dos.detener)
        url_uno, url_dos = uno.iniciar(), dos.iniciar()
        self.assertTrue(url_uno.startswith("http://127.0.0.1:"))
        self.assertNotEqual(url_uno, url_dos)

    def test_sirve_los_estilos(self):
        servidor = Servidor()
        self.addCleanup(servidor.detener)
        with urllib.request.urlopen(servidor.iniciar() + "static/admin/css/base.css") as r:
            self.assertEqual(r.status, 200)
