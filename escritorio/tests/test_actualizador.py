import hashlib
import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from django.test import SimpleTestCase, override_settings

from escritorio import actualizador as act
from respaldos.respaldo import ErrorDeRespaldo

INSTALADOR = b"MZ instalador de mentira" * 5000
SUMA = hashlib.sha256(INSTALADOR).hexdigest()


class GitHubFalso(BaseHTTPRequestHandler):
    version, contenido, suma, cortar = "1.10.0", INSTALADOR, SUMA, False

    def do_GET(self):
        base = f"http://127.0.0.1:{self.server.server_port}"
        nombre = act.nombre_instalador(self.version)
        if self.path == "/latest":
            cuerpo = json.dumps({"tag_name": f"v{self.version}", "assets": [
                {"name": nombre, "browser_download_url": f"{base}/exe"},
                {"name": "SHA256SUMS.txt", "browser_download_url": f"{base}/sumas"},
            ]}).encode()
        elif self.path == "/sumas":
            cuerpo = f"{self.suma} *{nombre}\n".encode()
        else:
            cuerpo = self.contenido
        self.send_response(200)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo[:1000] if self.cortar and self.path == "/exe" else cuerpo)

    def log_message(self, *args):
        pass


@override_settings(VERSION="1.9.0")
class PruebaActualizador(SimpleTestCase):
    def setUp(self):
        self.handler = type("Falso", (GitHubFalso,), {})
        servidor = HTTPServer(("127.0.0.1", 0), self.handler)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        self.api = f"http://127.0.0.1:{servidor.server_port}/latest"
        self.addCleanup(shutil.rmtree, act.carpeta(), True)

    def bajar(self):
        return act.bajar(act.buscar(self.api, "1.9.0"))

    def test_compara_numeros_y_no_texto(self):
        self.assertEqual(act.buscar(self.api, "1.9.0").numero, "1.10.0")
        self.assertIsNone(act.buscar(self.api, "1.10.0"))
        self.assertIsNone(act.buscar(self.api, "2.0.0"))

    def test_sin_internet_no_falla(self):
        self.assertIsNone(act.buscar("http://127.0.0.1:1/", "1.0.0"))

    def test_baja_y_queda_lista(self):
        self.assertEqual(self.bajar().read_bytes(), INSTALADOR)
        self.assertEqual(act.lista(), "1.10.0")

    def test_suma_incorrecta_se_descarta(self):
        self.handler.suma = "0" * 64
        with self.assertRaises(act.ErrorDeActualizacion):
            self.bajar()
        self.assertEqual(list(act.carpeta().iterdir()), [])
        self.assertIsNone(act.lista())

    def test_descarga_cortada_no_queda_lista(self):
        self.handler.cortar = True
        with self.assertRaises(act.ErrorDeActualizacion):
            self.bajar()
        self.assertEqual(list(act.carpeta().iterdir()), [])
        self.assertIsNone(act.lista())

    @mock.patch.object(act, "hacer_backup")
    @mock.patch.object(act.subprocess, "Popen")
    def test_instala_con_backup_y_deja_de_intentar_a_los_dos_fallos(self, popen, backup):
        self.bajar()
        self.assertTrue(act.instalar(reabrir=True))
        self.assertIn("/REABRIR=1", popen.call_args.args[0])
        # Quien espera ve el progreso, y no puede cortarlo por la mitad.
        self.assertIn("/SILENT", popen.call_args.args[0])
        self.assertIn("/NOCANCEL", popen.call_args.args[0])
        self.assertTrue(act.instalar(reabrir=False))
        self.assertNotIn("/REABRIR=1", popen.call_args.args[0])
        self.assertIn("/VERYSILENT", popen.call_args.args[0])
        self.assertFalse(act.instalar(reabrir=False))
        self.assertEqual((popen.call_count, backup.call_count), (2, 2))

    @mock.patch.object(act, "hacer_backup", side_effect=ErrorDeRespaldo("sin disco"))
    @mock.patch.object(act.subprocess, "Popen")
    def test_sin_backup_no_instala_ni_gasta_intentos(self, popen, backup):
        self.bajar()
        for _ in range(3):
            self.assertFalse(act.instalar(reabrir=False))
        popen.assert_not_called()
        self.assertEqual(act.lista(), "1.10.0")

    @mock.patch.object(act, "hacer_backup")
    @mock.patch.object(act.subprocess, "Popen")
    def test_no_ejecuta_un_instalador_modificado_despues_de_bajarlo(self, popen, backup):
        self.bajar().write_bytes(b"otra cosa")
        self.assertFalse(act.instalar(reabrir=False))
        popen.assert_not_called()

    def test_al_abrir_ya_actualizada_se_limpia(self):
        self.bajar()
        with override_settings(VERSION="1.10.0"):
            act.limpiar()
        self.assertFalse(act.carpeta().exists())

    @mock.patch.object(act, "_guardar_estado", side_effect=OSError("disco lleno"))
    def test_si_no_puede_anotar_la_descarga_avisa(self, guardar):
        with self.assertRaises(act.ErrorDeActualizacion):
            self.bajar()
