import io
from datetime import timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.utils import timezone
from PIL import Image as ImagenPIL

from catalogos import estilo, generador
from catalogos.models import AperturaSeccion, CatalogoGenerado, DisenoCatalogo, Imagen
from inventario.models import GrupoVersiones, Producto, Sistema
from panel.tests.base import PruebaPanel, crear_producto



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
        if cambios:
            DisenoCatalogo.obtener()
            DisenoCatalogo.objects.update(**cambios)
        r = self.client.get("/diseno/hoja/", {"pagina": pagina})
        self.assertEqual(r.status_code, 200)
        return r.content.decode()

    def test_muestra_lo_guardado(self):
        html = self.ver(color_principal="#123456", distribucion="arriba", nuevo_texto="RECIÉN",
                        sin_stock_texto="AGOTADO", letra="georgia")
        for texto in ("--principal: #123456", "foto-arriba", ">RECIÉN<", ">AGOTADO<", "--letra: Georgia, serif"):
            self.assertIn(texto, html)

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
            self.assertEqual(self.client.get("/diseno/hoja/", {"pagina": pagina}).status_code, 404)

    def test_portada_seccion_y_sello_con_imagen(self):
        imagen = Imagen.objects.create(nombre="Foto", imagen=png("portada.png"))
        ruedas = Sistema.objects.get(nombre="Ruedas")
        AperturaSeccion.objects.create(diseno=DisenoCatalogo.obtener(), sistema=ruedas, imagen=imagen)
        self.assertIn("portada con-imagen", self.ver("portada", portada=imagen))
        html = self.ver(f"seccion-{ruedas.pk}")
        self.assertIn("apertura con-imagen", html)
        self.assertIn('src="/media/cache_pdf/', html)
        diseno = DisenoCatalogo.obtener()
        diseno.nuevo_imagen = png()
        diseno.save()
        html = self.ver()
        self.assertIn("sello nuevo ai con-dibujo", html)
        self.assertIn("/media/identidad/", html)


class EnElPdf(PruebaPanel):
    def test_lo_guardado_llega_al_pdf(self):
        diseno = DisenoCatalogo.obtener()
        diseno.color_fondo, diseno.sin_stock_forma, diseno.sin_stock_imagen = "#102030", "etiqueta", png()
        diseno.save()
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

    def test_sin_stock_le_gana_al_nuevo_en_la_misma_esquina(self):
        d = DisenoCatalogo(sin_stock_forma="etiqueta", sin_stock_esquina="ai")
        self.assertTrue(estilo.para_plantilla(d)["sin_stock"]["tapa_nuevo"])
        d.sin_stock_forma = "diagonal"
        self.assertFalse(estilo.para_plantilla(d)["sin_stock"]["tapa_nuevo"])
