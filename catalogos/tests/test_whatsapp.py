import re
from datetime import date
from html import unescape
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from catalogos import generador, whatsapp
from catalogos.models import CatalogoGenerado, DisenoCatalogo
from inventario.models import GrupoVersiones
from panel.tests.base import PruebaPanel, crear_producto

NUMERO = "59899123456"


def mensaje(url):
    return parse_qs(urlsplit(url).query)["text"][0]


class Numero(SimpleTestCase):
    def test_queda_solo_con_digitos(self):
        for texto in ("+598 99 123 456", "598-99-123-456", "00598 99123456", " (598) 99.123.456 "):
            with self.subTest(texto=texto):
                self.assertEqual(whatsapp.limpiar_numero(texto), NUMERO)
        self.assertEqual(whatsapp.limpiar_numero("  "), "")

    def test_rechaza_los_que_no_abririan_un_chat(self):
        for texto in ("099 123 456", "99123456", "5989912345678901", "wa.me/59899123456", "+"):
            with self.subTest(texto=texto), self.assertRaises(ValidationError):
                whatsapp.limpiar_numero(texto)


class Catalogo(PruebaPanel):
    def setUp(self):
        super().setUp()
        self.diseno = DisenoCatalogo.obtener()
        self.diseno.whatsapp = NUMERO
        self.diseno.save()

    def links(self):
        """Los links a WhatsApp del HTML que se manda a imprimir."""
        with (
            mock.patch.object(generador.respaldo, "hacer_backup"),
            mock.patch.object(generador, "imprimir_pdf", side_effect=generador.ErrorDeGeneracion) as imprimir,
            self.assertRaises(generador.ErrorDeGeneracion),
        ):
            generador.generar(CatalogoGenerado(tipo="completo", incluir_sin_stock=True))
        self.html = imprimir.call_args.args[0]
        pares = re.findall(r'<a class="(pedir[^"]*|escribinos)" href="([^"]+)"', self.html)
        return [(clase, unescape(url)) for clase, url in pares]

    def pedidos(self):
        return [mensaje(url) for clase, url in self.links() if clase.startswith("pedir")]

    def test_mensaje_de_un_producto(self):
        p = crear_producto("FR-1", 'Cámara 26" & válvula #2', precio="18.50")
        url = whatsapp.link_pedido(NUMERO, p, date(2027, 1, 5))
        self.assertTrue(url.startswith(f"https://wa.me/{NUMERO}?text="))
        # Lo mismo después de pasar por la plantilla, que escapa el HTML.
        p.refresh_from_db()
        self.assertEqual(
            mensaje(whatsapp.link_pedido(NUMERO, p, date(2027, 1, 5))),
            '¡Hola! Quiero pedir:\n• Cámara 26" & válvula #2 (código FR-1), US$ 18,50\n'
            "Cantidad: 1\nCatálogo del 05/01/2027",
        )
        self.assertIn('Cámara 26" & válvula #2 (código FR-1), US$ 18,50', self.pedidos()[0])

    def test_sin_precio_no_lo_menciona(self):
        crear_producto()
        [texto] = self.pedidos()
        self.assertNotIn("US$", texto)

    def test_sin_stock_consulta_en_vez_de_pedir(self):
        crear_producto(en_stock=False)
        [texto] = self.pedidos()
        self.assertIn("¿Cuándo vuelve a entrar", texto)
        self.assertNotIn("Cantidad", texto)
        self.assertIn(">Consultar</a>", self.html)

    def test_un_boton_por_version_con_su_codigo(self):
        grupo = GrupoVersiones.objects.create(nombre="Cable")
        crear_producto("C-1", "Cable", grupo=grupo, version="Delantero")
        crear_producto("C-2", "Cable", grupo=grupo, version="Trasero", en_stock=False)
        textos = self.pedidos()
        self.assertEqual(len(textos), 2)
        self.assertIn("Cable - Delantero (código C-1)", textos[0])
        self.assertIn("Cable - Trasero (código C-2)", textos[1])

    def test_sin_numero_el_catalogo_no_lleva_links(self):
        self.diseno.whatsapp = ""
        self.diseno.save()
        crear_producto()
        self.assertEqual(self.links(), [])
        self.assertNotIn("wa.me", self.html)


class Configuracion(PruebaPanel):
    def guardar(self, numero):
        return self.client.post("/admin/catalogos/disenocatalogo/1/change/", {
            "nombre_negocio": "Demo", "whatsapp": numero, "textos_sobre_imagenes": "on",
            "aperturas-TOTAL_FORMS": "0", "aperturas-INITIAL_FORMS": "0",
        }, follow=True)

    def test_se_guarda_limpio(self):
        self.guardar("+598 99 123 456")
        self.assertEqual(DisenoCatalogo.obtener().whatsapp, NUMERO)

    def test_un_numero_sin_codigo_de_pais_avisa_y_no_se_guarda(self):
        self.assertContains(self.guardar("099 123 456"), "Falta el código de país")
        self.assertEqual(DisenoCatalogo.obtener().whatsapp, "")
