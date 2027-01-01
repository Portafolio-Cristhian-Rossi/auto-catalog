import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from .base import PruebaPanel


class Iconos(SimpleTestCase):
    def test_los_que_se_usan_existen_y_los_que_existen_se_usan(self):
        base = Path(settings.BASE_DIR)
        dibujos = base / "panel/templates/panel/_iconos.html"
        hay = re.findall(r'<symbol id="ic-([\w-]+)"', dibujos.read_text(encoding="utf-8"))
        self.assertEqual(len(hay), len(set(hay)))
        # Los que se eligen con una variable: los pasos del menú, las flechas y los avisos.
        usados = {"estructura", "diseno", "producto", "arriba", "abajo", "deshacer", "codigo", "tipo", "marca", "fecha",
                  "nombre", "caracteristicas", "precio", "completar", "recuadro", "imagen", "parte", "negocio",
                  "color", "nuevo", "sin-stock", "whatsapp"}
        archivos = [*(base / "panel/templates").rglob("*.html"), *(base / "templates").rglob("*.html"),
                    *(base / "panel/static").rglob("*.js")]
        for archivo in archivos:
            texto = archivo.read_text(encoding="utf-8")
            if archivo != dibujos:
                usados |= set(re.findall(r'href="#ic-([\w-]+)"', texto))
            for llamada in re.findall(r"\bic\(([^()]*)\)", texto):
                usados |= set(re.findall(r'"([\w-]+)"', llamada))
        usados.discard("NOMBRE")
        self.assertEqual(usados, set(hay))


class Paginas(PruebaPanel):
    def test_cada_pagina_trae_los_dibujos(self):
        for url in ("/", "/productos/", "/estructura/", "/admin/catalogos/imagen/"):
            with self.subTest(url):
                self.assertContains(self.client.get(url), 'id="ic-marca"', count=1)
