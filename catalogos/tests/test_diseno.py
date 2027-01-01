import io
from datetime import timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.utils import timezone
from PIL import Image as ImagenPIL

from catalogos import estilo, generador
from catalogos.models import CatalogoGenerado, DisenoCatalogo, Imagen
from inventario.models import GrupoVersiones, Producto, Sistema
from panel.tests.base import PruebaPanel, crear_producto

from .base import datos_del_diseno

CAMBIO = "/admin/catalogos/disenocatalogo/1/change/"
VISTA = "/admin/catalogos/disenocatalogo/vista-previa/"


def png(nombre="sello.png"):
    datos = io.BytesIO()
    ImagenPIL.new("RGB", (8, 8), "blue").save(datos, "PNG")
    return SimpleUploadedFile(nombre, datos.getvalue(), "image/png")


class Contraste(SimpleTestCase):
    def test_el_texto_se_lee_sobre_cualquier_color(self):
        for color, texto in [("#d62828", "#ffffff"), ("#bfe6fa", "#1d1d1d"), ("#ffff00", "#1d1d1d"),
                             ("#000000", "#ffffff"), ("#FFFFFF", "#1d1d1d")]:
            with self.subTest(color=color):
                self.assertEqual(estilo.texto_sobre(color), texto)


class VistaPrevia(PruebaPanel):
    def ver(self, pagina="productos", **cambios):
        r = self.client.post(VISTA, datos_del_diseno(**cambios) | {"pagina": pagina})
        self.assertEqual(r.status_code, 200)
        return r.content.decode()

    def test_muestra_lo_elegido_sin_guardarlo(self):
        html = self.ver(color_principal="#123456", distribucion="arriba", nuevo_texto="RECIÉN",
                        sin_stock_texto="AGOTADO", letra="georgia")
        for texto in ("--principal: #123456", "foto-arriba", ">RECIÉN<", ">AGOTADO<", "--letra: Georgia, serif"):
            self.assertIn(texto, html)
        self.assertEqual(DisenoCatalogo.obtener().color_principal, "#d62828")

    def test_siempre_hay_un_nuevo_y_un_sin_stock(self):
        vacia = self.ver()
        viejo = timezone.localdate() - timedelta(days=400)
        for i in range(4):
            crear_producto(f"FR-{i}", fecha_alta=viejo)
        for html in (vacia, self.ver()):
            self.assertIn('class="sello nuevo', html)
            self.assertIn('class="banda-sin-stock', html)
            self.assertIn('class="versiones"', html)
        self.assertEqual(Producto.objects.filter(fecha_alta=viejo, en_stock=True).count(), 4)

    def test_todas_las_paginas_con_y_sin_productos(self):
        frenos, ruedas = Sistema.objects.get(nombre="Frenos"), Sistema.objects.get(nombre="Ruedas")
        for vuelta in range(2):
            for pagina in ("productos", "portada", "indice", f"seccion-{frenos.pk}", f"seccion-{ruedas.pk}"):
                with self.subTest(pagina=pagina, vuelta=vuelta):
                    html = self.ver(pagina)
                    self.assertEqual(html.count('<section class="pagina'), 1)
                    self.assertNotIn("file://", html)
            crear_producto(f"FR-{vuelta}")
            grupo = GrupoVersiones.objects.create(nombre="Cable")
            crear_producto(f"C-{vuelta}", grupo=grupo, version="A")
        self.assertIn("Ruedas", self.ver(f"seccion-{ruedas.pk}"))

    def test_una_seccion_que_no_existe(self):
        for pagina in ("seccion-9999", "seccion-x"):
            r = self.client.post(VISTA, datos_del_diseno() | {"pagina": pagina})
            self.assertEqual(r.status_code, 404)
        self.assertEqual(self.client.get(VISTA).status_code, 405)

    def test_portada_y_seccion_elegidas_sin_guardar(self):
        imagen = Imagen.objects.create(nombre="Foto", imagen=png("portada.png"))
        ruedas = Sistema.objects.get(nombre="Ruedas")
        self.assertIn("portada con-imagen", self.ver("portada", portada=imagen.pk))
        html = self.ver(f"seccion-{ruedas.pk}", **{
            "aperturas-TOTAL_FORMS": "1", "aperturas-0-sistema": ruedas.pk, "aperturas-0-imagen": imagen.pk,
        })
        self.assertIn("apertura con-imagen", html)
        self.assertIn('src="/media/cache_pdf/', html)

    def test_imagen_propia_recien_elegida(self):
        html = self.ver(nuevo_imagen=png())
        self.assertIn("data:image/png;base64,", html)
        self.assertIn("sello nuevo ai con-dibujo", html)
        self.assertFalse(DisenoCatalogo.obtener().nuevo_imagen)

    def test_lo_que_esta_mal_escrito_no_rompe(self):
        html = self.ver(whatsapp="099", color_precio="rojo;}", nuevo_texto="")
        self.assertIn("--precio: #bfe6fa", html)
        self.assertNotIn("rojo;}", html)


class Guardar(PruebaPanel):
    def test_lo_guardado_llega_al_pdf(self):
        r = self.client.post(CAMBIO, datos_del_diseno(
            color_fondo="#102030", sin_stock_forma="etiqueta", sin_stock_imagen=png()), follow=True)
        self.assertContains(r, "Diseño guardado")
        crear_producto(en_stock=False)
        with (
            mock.patch.object(generador.respaldo, "hacer_backup"),
            mock.patch.object(generador, "imprimir_pdf", side_effect=generador.ErrorDeGeneracion) as imprimir,
            self.assertRaises(generador.ErrorDeGeneracion),
        ):
            generador.generar(CatalogoGenerado(incluir_sin_stock=True))
        html = imprimir.call_args.args[0]
        self.assertIn("--fondo-pagina: #102030", html)
        self.assertIn("--texto-pagina: #ffffff", html)
        self.assertRegex(html, r"sello agotado bi con-dibujo\" style=\"background-image:url\('file:///")

    def test_un_color_invalido_no_se_guarda(self):
        self.client.post(CAMBIO, datos_del_diseno(color_precio="red"))
        self.assertEqual(DisenoCatalogo.obtener().color_precio, "#bfe6fa")

    def test_sin_stock_le_gana_al_nuevo_en_la_misma_esquina(self):
        d = DisenoCatalogo(sin_stock_forma="etiqueta", sin_stock_esquina="ai")
        self.assertTrue(estilo.para_plantilla(d)["sin_stock"]["tapa_nuevo"])
        d.sin_stock_forma = "diagonal"
        self.assertFalse(estilo.para_plantilla(d)["sin_stock"]["tapa_nuevo"])
