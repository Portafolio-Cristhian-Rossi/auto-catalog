import io

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image as ImagenPIL

from catalogos.models import AperturaSeccion, CatalogoGenerado, Dibujo, DisenoCatalogo, Imagen
from inventario.models import Sistema

from .base import PruebaPanel


def foto(nombre="Foto de tapa.png"):
    datos = io.BytesIO()
    ImagenPIL.new("RGB", (8, 8), "blue").save(datos, "PNG")
    return SimpleUploadedFile(nombre, datos.getvalue(), "image/png")


class PruebaDiseno(PruebaPanel):
    def hacer(self, accion, codigo=200, **datos):
        r = self.client.post(f"/diseno/{accion}/guardar/", datos)
        self.assertEqual(r.status_code, codigo, r.content)
        return r.json()

    @property
    def diseno(self):
        return DisenoCatalogo.obtener()


class Cambiar(PruebaDiseno):
    def test_varios_campos_son_un_solo_paso(self):
        r = self.hacer("cambiar", color_principal="#0b5f8d", color_precio="#ffe08a")
        self.assertEqual(r["estado"]["pasos"], 1)
        self.assertEqual(self.diseno.color_principal, "#0b5f8d")
        r = self.hacer("deshacer")
        self.assertEqual(r["estado"]["pasos"], 0)
        self.assertEqual((self.diseno.color_principal, self.diseno.color_precio), ("#d62828", "#bfe6fa"))

    def test_lo_que_esta_mal_no_se_guarda(self):
        for campo, valor in [("color_precio", "rojo;}"), ("letra", "comic"), ("nombre_negocio", " "),
                             ("nuevo_texto", "x" * 15), ("whatsapp", "099")]:
            with self.subTest(campo):
                antes = getattr(self.diseno, campo)
                r = self.hacer("cambiar", 400, **{campo: valor})
                self.assertTrue(r["error"])
                self.assertEqual(getattr(self.diseno, campo), antes)
                self.assertEqual(r["estado"]["pasos"], 0)

    def test_solo_los_campos_del_diseno(self):
        self.hacer("cambiar", 404, dibujo="2")
        self.hacer("cambiar", 404)
        self.assertEqual(self.client.post("/diseno/inventada/guardar/").status_code, 404)
        self.assertEqual(self.client.get("/diseno/cambiar/guardar/").status_code, 405)

    def test_elegir_lo_mismo_no_es_un_paso(self):
        self.assertEqual(self.hacer("cambiar", letra="segoe")["estado"]["pasos"], 0)

    def test_tildes(self):
        self.hacer("cambiar", indice_con_bosquejo="0")
        self.assertFalse(self.diseno.indice_con_bosquejo)

    def test_volver_al_original_no_toca_lo_del_negocio(self):
        self.hacer("cambiar", nombre_negocio="Otra", whatsapp="+598 99 123 456", letra="georgia")
        self.hacer("archivo", campo="nuevo_imagen", archivo=foto())
        self.hacer("original")
        d = self.diseno
        self.assertEqual((d.nombre_negocio, d.whatsapp, d.letra), ("Otra", "59899123456", "segoe"))
        self.assertFalse(d.nuevo_imagen)
        self.hacer("deshacer")
        self.assertEqual(self.diseno.letra, "georgia")
        self.assertTrue(self.diseno.nuevo_imagen)


class Deshacer(PruebaDiseno):
    def test_varios_pasos_y_no_toca_el_dibujo_de_la_bici(self):
        for color in ("#111111", "#222222", "#333333"):
            self.hacer("cambiar", color_fondo=color)
        otro = Dibujo.objects.get(incluido="ruta")
        DisenoCatalogo.objects.update(dibujo=otro)
        for color in ("#222222", "#111111", "#ffffff"):
            self.hacer("deshacer")
            self.assertEqual(self.diseno.color_fondo, color)
        self.assertEqual(self.diseno.dibujo, otro)
        self.assertIn("nada más", self.hacer("deshacer", 400)["error"])

    def test_hay_un_limite(self):
        for i in range(33):
            r = self.hacer("cambiar", nuevo_texto=f"N{i}")
        self.assertEqual(r["estado"]["pasos"], 30)

    def test_si_la_parte_ya_no_esta_igual_deshace(self):
        parte = Sistema.objects.create(nombre="Eléctricas")
        self.hacer("subir-imagen", donde=parte.pk, archivo=foto())
        self.hacer("cambiar", letra="arial")
        parte.delete()
        self.hacer("deshacer")
        self.assertEqual(self.diseno.letra, "segoe")


class Archivos(PruebaDiseno):
    def test_logo(self):
        svg = SimpleUploadedFile("logo.svg", b'<svg xmlns="http://www.w3.org/2000/svg"/>')
        self.assertTrue(self.hacer("archivo", campo="logo", archivo=svg)["estado"]["archivos"]["logo"])
        self.hacer("archivo", campo="logo")
        self.assertFalse(self.diseno.logo)
        self.hacer("deshacer")
        self.assertTrue(self.diseno.ruta_logo.exists())

    def test_los_que_no_son_imagenes(self):
        for campo, nombre in [("logo", "a.svg"), ("logo", "a.png"), ("logo", "a.exe"), ("nuevo_imagen", "a.svg")]:
            with self.subTest(campo=campo, nombre=nombre):
                self.hacer("archivo", 400, campo=campo, archivo=SimpleUploadedFile(nombre, b"hola"))
        self.hacer("archivo", 404, campo="portada", archivo=foto())


class Imagenes(PruebaDiseno):
    def setUp(self):
        super().setUp()
        self.frenos = Sistema.objects.get(nombre="Frenos")

    def test_subir_la_deja_puesta_y_deshacer_la_saca(self):
        self.hacer("subir-imagen", donde="portada", archivo=foto())
        self.assertEqual(self.diseno.portada.nombre, "Foto de tapa")
        self.hacer("deshacer")
        self.assertIsNone(self.diseno.portada)
        self.assertFalse(Imagen.objects.exists())

    def test_elegir_y_sacar(self):
        i = Imagen.objects.create(nombre="A", imagen=foto())
        r = self.hacer("imagen", donde=self.frenos.pk, imagen=i.pk)
        self.assertEqual(r["estado"]["aperturas"], {str(self.frenos.pk): i.pk})
        self.assertEqual(self.hacer("imagen", donde=self.frenos.pk, imagen="")["estado"]["aperturas"], {})
        self.hacer("imagen", 404, donde="nada", imagen=i.pk)

    def test_borrar_y_deshacer_la_repone_en_todos_lados(self):
        i = Imagen.objects.create(nombre="A", imagen=foto())
        catalogo = CatalogoGenerado.objects.create(tipo="completo", archivo="catalogos/x.pdf", portada=i)
        self.hacer("imagen", donde="portada", imagen=i.pk)
        self.hacer("imagen", donde=self.frenos.pk, imagen=i.pk)
        self.hacer("borrar-imagen", imagen=i.pk)
        self.assertFalse(AperturaSeccion.objects.exists())
        self.hacer("deshacer")
        catalogo.refresh_from_db()
        self.assertEqual((self.diseno.portada, catalogo.portada), (i, i))
        self.assertEqual(AperturaSeccion.objects.get().imagen, i)

    def test_cambiar_el_nombre(self):
        i = Imagen.objects.create(nombre="A", imagen=foto())
        self.hacer("nombre-imagen", imagen=i.pk, nombre="Tapa")
        self.assertEqual(Imagen.objects.get().nombre, "Tapa")
        self.hacer("nombre-imagen", 400, imagen=i.pk, nombre=" ")
        self.hacer("deshacer")
        self.assertEqual(Imagen.objects.get().nombre, "A")
