from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from catalogos.models import Dibujo, DisenoCatalogo
from inventario.models import Atributo, Marca, Producto, Sistema, TipoPieza

from .base import PruebaPanel, crear_producto


def foto(ancho=60, alto=30, orientacion=None, nombre="mi bici.jpg"):
    exif = Image.Exif()
    if orientacion:
        exif[274] = orientacion
    datos = BytesIO()
    Image.new("RGB", (ancho, alto), "red").save(datos, "JPEG", exif=exif)
    return SimpleUploadedFile(nombre, datos.getvalue())


class PruebaEstructura(PruebaPanel):
    def setUp(self):
        super().setUp()
        self.frenos = Sistema.objects.get(nombre="Frenos")
        self.ruedas = Sistema.objects.get(nombre="Ruedas")

    def accion(self, cual, espera=200, **datos):
        r = self.client.post(reverse("panel:estructura_accion", args=[cual]), datos)
        self.assertEqual(r.status_code, espera, r.content[:300])
        return r.json()

    def error(self, cual, **datos):
        return self.accion(cual, espera=400, **datos)["error"]

    def recuadro(self, parte):
        partes = self.client.get(reverse("panel:estructura")).context["estado"]["partes"]
        return next(p["recuadro"] for p in partes if p["id"] == parte.pk)


class Partes(PruebaEstructura):
    def test_agregar_parte_y_tipo_van_al_final(self):
        self.accion("agregar", clase="parte", nombre="  Suspensión ")
        nueva = Sistema.objects.last()
        self.assertEqual(nueva.nombre, "Suspensión")
        self.assertIsNone(self.recuadro(nueva))
        self.accion("agregar", clase="tipo", nombre="Horquillas", parte=nueva.pk)
        self.assertEqual(nueva.tipos.get().nombre, "Horquillas")

    def test_no_acepta_nombres_repetidos_ni_vacios(self):
        antes = Sistema.objects.count()
        self.assertIn("Ya existe", self.error("agregar", clase="parte", nombre="FRENOS"))
        self.assertIn("Escribí un nombre", self.error("agregar", clase="parte", nombre=" "))
        self.assertEqual(Sistema.objects.count(), antes)
        self.assertIn("Ya existe", self.error("renombrar", clase="parte", id=self.frenos.pk, nombre="ruedas"))

    def test_renombrar(self):
        self.accion("renombrar", clase="parte", id=self.frenos.pk, nombre="Frenado")
        # Cambiar solo una mayúscula de su propio nombre no es repetirlo.
        self.accion("renombrar", clase="parte", id=self.frenos.pk, nombre="FRENADO")
        self.frenos.refresh_from_db()
        self.assertEqual(self.frenos.nombre, "FRENADO")

    def test_no_borra_lo_que_tiene_productos(self):
        p = crear_producto(estado="discontinuado", marca=Marca.objects.create(nombre="Una"))
        for clase, o in (("parte", self.frenos), ("tipo", p.tipo_pieza), ("marca", p.marca)):
            self.assertIn("tiene 1 producto,", self.error("borrar", clase=clase, id=o.pk))
        self.assertTrue(Producto.objects.filter(pk=p.pk, tipo_pieza__sistema=self.frenos).exists())

    def test_borrar_una_parte_y_deshacerlo_vuelve_con_todo(self):
        tipo = self.ruedas.tipos.first()
        Atributo.objects.create(tipo_pieza=tipo, nombre="Rodado de prueba")
        tipos, recuadro = set(self.ruedas.tipos.values_list("pk", "nombre", "orden")), self.recuadro(self.ruedas)
        self.assertTrue(self.accion("borrar", clase="parte", id=self.ruedas.pk)["deshacer"])
        self.assertFalse(TipoPieza.objects.filter(sistema_id=self.ruedas.pk).exists())
        self.accion("deshacer")
        self.assertEqual(set(self.ruedas.tipos.values_list("pk", "nombre", "orden")), tipos)
        self.assertTrue(tipo.atributos.filter(nombre="Rodado de prueba").exists())
        self.assertEqual(self.recuadro(self.ruedas), recuadro)
        self.assertIn("Ya no se puede", self.error("deshacer"))

    def test_deshacer_no_pisa_un_nombre_que_se_volvio_a_usar(self):
        marca = Marca.objects.create(nombre="Una")
        self.accion("borrar", clase="marca", id=marca.pk)
        Marca.objects.create(nombre="Una")
        self.assertIn("ya hay otra cosa", self.error("deshacer"))
        self.assertEqual(Marca.objects.filter(nombre="Una").count(), 1)

    def test_otro_cambio_cierra_la_posibilidad_de_deshacer(self):
        self.accion("borrar", clase="parte", id=self.ruedas.pk)
        self.accion("renombrar", clase="parte", id=self.frenos.pk, nombre="Frenado")
        self.assertIn("Ya no se puede", self.error("deshacer"))

    def test_mover(self):
        nombres = list(Sistema.objects.values_list("nombre", flat=True))
        segunda = Sistema.objects.all()[1]
        self.accion("mover", clase="parte", id=segunda.pk, hacia="arriba")
        self.accion("mover", clase="parte", id=segunda.pk, hacia="arriba")  # ya está en la punta
        self.assertEqual(
            list(Sistema.objects.values_list("nombre", flat=True)), [nombres[1], nombres[0], *nombres[2:]]
        )
        tipos = list(self.frenos.tipos.values_list("pk", flat=True))
        self.accion("mover", clase="tipo", id=tipos[0], hacia="abajo")
        self.assertEqual(list(self.frenos.tipos.values_list("pk", flat=True))[:2], [tipos[1], tipos[0]])

    def test_pasar_un_tipo_lleva_sus_productos_y_se_deshace(self):
        p = crear_producto()
        self.accion("pasar", id=p.tipo_pieza_id, parte=self.ruedas.pk)
        self.assertEqual(Producto.objects.get().tipo_pieza.sistema, self.ruedas)
        self.accion("deshacer")
        self.assertEqual(Producto.objects.get().tipo_pieza.sistema, self.frenos)
        TipoPieza.objects.create(sistema=self.ruedas, nombre=p.tipo_pieza.nombre.upper())
        self.assertIn("Ya existe", self.error("pasar", id=p.tipo_pieza_id, parte=self.ruedas.pk))

    def test_lo_que_ya_no_esta_avisa_y_manda_como_quedo(self):
        r = self.accion("renombrar", espera=404, clase="parte", id=99999, nombre="X")
        self.assertIn("otra ventana", r["error"])
        self.assertIn("partes", r["estado"])


class Bici(PruebaEstructura):
    def dibujo(self, clave):
        return Dibujo.objects.get(incluido=clave)

    def test_parte_nueva_directo_en_la_imagen(self):
        self.accion("agregar", clase="parte", nombre="Suspensión", x="50", y="22")
        self.assertEqual(self.recuadro(Sistema.objects.last()), {"x": 50, "y": 22, "px": None, "py": None})

    def test_mover_un_recuadro_no_sale_de_la_imagen(self):
        self.accion("ubicar", id=self.frenos.pk, x="120", y="-4", px="30.5", py="40")
        self.assertEqual(self.recuadro(self.frenos), {"x": 100, "y": 0, "px": 30.5, "py": 40})
        self.accion("ubicar", espera=400, id=self.frenos.pk, x="nada", y="1")

    def test_sacar_deja_la_parte_y_se_deshace(self):
        antes = self.recuadro(self.frenos)
        self.accion("sacar", id=self.frenos.pk)
        self.assertIsNone(self.recuadro(self.frenos))
        self.assertTrue(Sistema.objects.filter(pk=self.frenos.pk).exists())
        self.accion("deshacer")
        self.assertEqual(self.recuadro(self.frenos), antes)

    def test_cada_dibujo_recuerda_sus_recuadros(self):
        direccion = Sistema.objects.get(nombre="Dirección y cabina")
        self.accion("ubicar", id=self.frenos.pk, x="40", y="50")
        self.accion("usar-dibujo", id=self.dibujo("paseo").pk)
        # Arranca con los del anterior, y los puntos en su lugar del dibujo nuevo.
        self.assertEqual(self.recuadro(self.frenos)["x"], 40)
        self.assertEqual(self.recuadro(direccion)["px"], 65.0)
        self.accion("sacar", id=self.frenos.pk)
        self.accion("usar-dibujo", id=self.dibujo("clasica").pk)
        self.assertEqual(self.recuadro(self.frenos)["x"], 40)
        self.accion("usar-dibujo", id=self.dibujo("paseo").pk)
        self.assertIsNone(self.recuadro(self.frenos))

    def test_borrar_y_reponer_dibujos(self):
        self.assertIn("en uso", self.error("borrar", clase="dibujo", id=self.dibujo("clasica").pk))
        r = self.accion("borrar", clase="dibujo", id=self.dibujo("ruta").pk)
        self.assertEqual((len(r["estado"]["dibujos"]), r["estado"]["para_reponer"]), (4, 1))
        self.assertEqual(len(self.accion("deshacer")["estado"]["dibujos"]), 5)
        self.accion("borrar", clase="dibujo", id=self.dibujo("ruta").pk)
        self.assertEqual(len(self.accion("reponer-dibujos")["estado"]["dibujos"]), 5)

    def subir(self, archivo):
        self.accion("agregar-dibujo", archivo=archivo)
        d = Dibujo.objects.last()
        self.addCleanup(d.archivo.storage.delete, d.archivo.name)
        return d

    def test_subir_una_foto_girada_y_un_svg(self):
        d = self.subir(foto(orientacion=6))
        self.assertEqual((d.nombre, d.proporcion), ("mi bici", 0.5))
        self.accion("usar-dibujo", id=d.pk)
        self.assertEqual(DisenoCatalogo.obtener().dibujo, d)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.subir(SimpleUploadedFile("b.svg", b'<svg viewBox="0 0 300 100"/>')).proporcion, 3)
        self.assertEqual(self.subir(SimpleUploadedFile("c.svg", b"<svg width='20px' height='10'/>")).proporcion, 2)

    def test_no_acepta_lo_que_no_es_una_imagen(self):
        for nombre, datos in (("a.jpg", b"hola"), ("a.pdf", b"%PDF"), ("a.svg", b"<html>"), ("a.svg", b"<svg/>")):
            with self.subTest(nombre=nombre, datos=datos):
                self.error("agregar-dibujo", archivo=SimpleUploadedFile(nombre, datos))
        self.error("agregar-dibujo")
        self.assertEqual(Dibujo.objects.count(), 5)


class Marcas(PruebaEstructura):
    def test_agregar_poner_y_quitar_el_logo(self):
        self.accion("agregar", clase="marca", nombre="Una")
        self.assertIn("Ya existe", self.error("agregar", clase="marca", nombre="una"))
        marca = Marca.objects.get(nombre="Una")
        r = self.accion("logo", id=marca.pk, archivo=foto())
        marca.refresh_from_db()
        self.addCleanup(marca.logo.storage.delete, marca.logo.name)
        self.assertTrue(next(m for m in r["estado"]["marcas"] if m["id"] == marca.pk)["logo"])
        self.accion("logo", id=marca.pk)
        self.assertFalse(Marca.objects.get(pk=marca.pk).logo)
        self.accion("deshacer")
        self.assertTrue(Marca.objects.get(pk=marca.pk).logo)
        self.error("logo", id=marca.pk, archivo=SimpleUploadedFile("a.png", b"hola"))


class Menu(PruebaPanel):
    def faltan(self):
        return {p["clave"]: p["falta"] for p in self.client.get("/configuracion/").context["pasos"]()}

    def test_marca_lo_que_falta_para_el_catalogo(self):
        self.assertIn("logo", self.faltan()["diseno"])
        self.assertIn("productos", self.faltan()["productos"])
        self.assertEqual(self.faltan()["estructura"], "")
        DisenoCatalogo.objects.filter(pk=1).update(nombre_negocio="Otra")
        crear_producto()
        self.assertEqual(set(self.faltan().values()), {""})
