from unittest import TestCase
from unittest.mock import Mock

from catalogos.generador import ErrorDeGeneracion, abrir_navegador


class NoEsta(Exception):
    pass


def playwright_con(*instalados):
    def launch(channel=None):
        if channel not in instalados:
            raise NoEsta(channel)
        return channel or "chromium"

    return Mock(chromium=Mock(launch=launch))


class Navegador(TestCase):
    def test_edge_despues_chrome_despues_chromium(self):
        self.assertEqual(abrir_navegador(playwright_con("msedge", "chrome"), NoEsta), "msedge")
        self.assertEqual(abrir_navegador(playwright_con("chrome", None), NoEsta), "chrome")
        self.assertEqual(abrir_navegador(playwright_con(None), NoEsta), "chromium")

    def test_sin_ninguno_dice_que_instalar(self):
        with self.assertRaisesRegex(ErrorDeGeneracion, "Edge o Google Chrome"):
            abrir_navegador(playwright_con(), NoEsta)
