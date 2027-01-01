import io
import shutil
import tempfile
from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from PIL import Image

from catalogos.models import CatalogoGenerado, ItemCatalogo
from inventario.models import (
    Atributo,
    Etiqueta,
    FotoGrupo,
    FotoProducto,
    GrupoVersiones,
    Marca,
    Producto,
    TipoPieza,
    ValorAtributo,
)

from .base import PruebaPanel, crear_producto


def png(nombre="foto.png"):
    b = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(b, "PNG")
    return SimpleUploadedFile(nombre, b.getvalue(), "image/png")


class PruebaInventario(PruebaPanel):
    def setUp(self):
        super().setUp()
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajustes = override_settings(MEDIA_ROOT=carpeta)
        ajustes.enable()
        self.addCleanup(ajustes.disable)
        self.p = crear_producto(precio="4.20")
        self.clave = f"p{self.p.pk}"

    def hacer(self, accion, espera=200, **datos):
        r = self.client.post(reverse("panel:productos_accion", args=[accion]), datos)
        self.assertEqual(r.status_code, espera, r.content[:300])
        return r.json()

    def cambiar(self, campo, valor, espera=200, **de):
        return self.hacer("cambiar", espera, campo=campo, valor=valor, **(de or {"ficha": self.clave}))

    def deshacer(self):
        return self.hacer("deshacer")

    def ficha(self, clave=None):
        estado = self.client.get(reverse("panel:productos")).context["estado"]
        return next((f for f in estado["fichas"] if f["clave"] == (clave or self.clave)), None)

    def grupo(self, **datos):
        """Un grupo con dos versiones; la segunda sin stock."""
        g = GrupoVersiones.objects.create(nombre="Cable", vinetas="De acero")
        a = crear_producto("CA-1", "Cable", grupo=g, version="Delantero", precio="1.80", **datos)
        b = crear_producto("CA-2", "Cable", grupo=g, version="Trasero", precio="2.40", en_stock=False)
        return g, a, b


class Pantalla(PruebaInventario):
    def test_una_ficha_por_grupo(self):
        g, a, b = self.grupo()
        f = self.ficha(f"g{g.pk}")
        self.assertEqual([v["codigo"] for v in f["versiones"]], ["CA-1", "CA-2"])
        self.assertEqual((f["nombre"], f["vinetas"], f["falta"]), ("Cable", "De acero", ["la foto"]))
        self.assertIsNone(self.ficha(f"p{a.pk}"))

    def test_que_falta(self):
        crear_producto("X-1", precio=None, estado="discontinuado")
        q = crear_producto("X-2", precio=None)
        FotoProducto.objects.create(producto=self.p, imagen=png())
        self.assertEqual(self.ficha()["falta"], [])
        self.assertEqual(self.ficha(f"p{q.pk}")["falta"], ["la foto", "el precio"])
        self.assertEqual(self.client.get("/").context["para_completar"], 1)
        self.cambiar("nota", "confirmar")
        self.assertEqual(self.client.get("/").context["para_completar"], 2)

    def test_grupo_sin_fotos_muestra_las_de_la_version(self):
        g, a, b = self.grupo()
        FotoProducto.objects.create(producto=b, imagen=png())
        self.assertEqual(len(self.ficha(f"g{g.pk}")["fotos"]), 1)

    def test_los_datos_no_se_pueden_escapar_del_script(self):
        self.cambiar("nombre", "</script><b>")
        self.assertNotContains(self.client.get(reverse("panel:productos")), "</script><b>")

    def test_las_consultas_no_crecen_con_los_productos(self):
        def consultas():
            with CaptureQueriesContext(connection) as c:
                self.client.get(reverse("panel:productos"))
            return len(c)

        self.grupo()
        antes = consultas()
        for i in range(20):
            crear_producto(f"Z-{i}")
        self.assertEqual(consultas(), antes)


class Agregar(PruebaInventario):
    def datos(self, **otros):
        return {"nombre": "Horquilla 29", "tipo": self.p.tipo_pieza_id, "codigo": "HO-1", "precio": "1.250,5",
                "vinetas": "Aluminio\nNegra", "en_stock": "0"} | otros

    def test_agrega_con_marca_nueva_y_fotos(self):
        r = self.hacer("agregar", **self.datos(marca_nueva="Nueva", fotos=[png("a.png"), png("b.png")]))
        p = Producto.objects.get(codigo="HO-1")
        self.assertEqual(r["ficha"], f"p{p.pk}")
        self.assertEqual((str(p.precio), p.en_stock, p.marca.nombre, p.fotos.count()), ("1250.50", False, "Nueva", 2))
        self.assertEqual(p.lista_vinetas, ["Aluminio", "Negra"])

    def test_la_marca_nueva_no_se_repite(self):
        m = Marca.objects.create(nombre="Ñandú")
        self.hacer("agregar", **self.datos(marca_nueva=" ñandÚ "))
        self.assertEqual(Producto.objects.get(codigo="HO-1").marca, m)

    def test_lo_que_falta_se_avisa_y_no_queda_nada_a_medias(self):
        for cambio, mensaje in [({"nombre": " "}, "nombre"), ({"tipo": ""}, "tipo de pieza"), ({"codigo": ""}, "código"),
                                ({"codigo": "fr-1"}, "ya lo tiene"), ({"precio": "caro"}, "precio"),
                                ({"fotos": [SimpleUploadedFile("a.png", b"no")]}, "imagen")]:
            with self.subTest(cambio):
                r = self.hacer("agregar", 400, **self.datos(marca_nueva="Otra", **cambio))
                self.assertIn(mensaje, r["error"])
        self.assertEqual(Producto.objects.count(), 1)
        self.assertFalse(Marca.objects.filter(nombre="Otra").exists())


class Cambiar(PruebaInventario):
    def test_precios_como_se_escriben(self):
        for escrito, queda in [("4,5", "4.50"), ("4.5", "4.50"), ("1.250", "1250.00"), ("1.250,50", "1250.50"),
                               ("US$ 12", "12.00"), ("1.234.567", "1234567.00"), ("0,125", "0.13"), ("", None)]:
            with self.subTest(escrito):
                self.cambiar("precio", escrito, producto=self.p.pk)
                self.p.refresh_from_db()
                self.assertEqual(self.p.precio and str(self.p.precio), queda)
        for malo in ("-3", "abc", "1,2,3", "999999999", "1e5", "NaN"):
            with self.subTest(malo):
                self.cambiar("precio", malo, 400, producto=self.p.pk)

    def test_codigo_repetido(self):
        crear_producto("FR-2", "Otra")
        self.assertIn("ya lo tiene Otra", self.cambiar("codigo", "fr-2", 400, producto=self.p.pk)["error"])
        self.cambiar("codigo", "fr-1", producto=self.p.pk)  # el propio, con otra mayúscula

    def test_nombre_del_grupo_llega_a_sus_versiones(self):
        g, a, b = self.grupo()
        Producto.objects.filter(pk=b.pk).update(nombre="Cable especial")
        self.cambiar("nombre", "Cable de freno", ficha=f"g{g.pk}")
        self.assertEqual(list(g.versiones.order_by("codigo").values_list("nombre", flat=True)), ["Cable de freno", "Cable especial"])

    def test_marca_y_fecha_valen_para_todas_las_versiones(self):
        g, a, b = self.grupo()
        m = Marca.objects.create(nombre="M")
        self.cambiar("marca", m.pk, ficha=f"g{g.pk}")
        self.cambiar("alta", "2020-02-03", ficha=f"g{g.pk}")
        self.assertEqual(set(g.versiones.values_list("marca", "fecha_alta")), {(m.pk, date(2020, 2, 3))})
        self.cambiar("marca", "", ficha=f"g{g.pk}")
        self.assertFalse(g.versiones.exclude(marca=None).exists())
        for mala in ("2020-02-31", "ayer", ""):
            self.cambiar("alta", mala, 400, ficha=f"g{g.pk}")

    def test_cambiar_de_tipo_conserva_las_medidas_que_sirven(self):
        otro = TipoPieza.objects.exclude(pk=self.p.tipo_pieza_id).first()
        Atributo.objects.all().delete()
        ancho, rojo = (Atributo.objects.create(tipo_pieza=self.p.tipo_pieza, nombre=n) for n in ("Ancho", "Rojo"))
        destino = Atributo.objects.create(tipo_pieza=otro, nombre="Ancho")
        for a in (ancho, rojo):
            self.hacer("medida", producto=self.p.pk, medida=a.pk, valor="5")
        self.cambiar("tipo", otro.pk)
        self.assertEqual(list(self.p.valores.values_list("atributo", flat=True)), [destino.pk])
        self.deshacer()
        self.p.refresh_from_db()
        self.assertEqual(self.p.tipo_pieza_id, ancho.tipo_pieza_id)
        self.assertEqual(set(self.p.valores.values_list("atributo", flat=True)), {ancho.pk, rojo.pk})

    def test_medidas(self):
        a = Atributo.objects.create(tipo_pieza=self.p.tipo_pieza, nombre="Largo")
        ajena = Atributo.objects.create(tipo_pieza=TipoPieza.objects.exclude(pk=self.p.tipo_pieza_id).first(), nombre="X")
        self.hacer("medida", producto=self.p.pk, medida=a.pk, valor=" 30 ")
        self.assertEqual(self.ficha()["versiones"][0]["medidas"], {a.pk: "30"})
        self.hacer("medida", producto=self.p.pk, medida=a.pk, valor="")
        self.assertFalse(ValorAtributo.objects.filter(producto=self.p).exists())
        self.hacer("medida", 404, producto=self.p.pk, medida=ajena.pk, valor="1")

    def test_nota_para_revisar(self):
        self.cambiar("nota", "¿Precio por par?")
        self.assertEqual((self.ficha()["revisar"], self.ficha()["nota"]), (True, "¿Precio por par?"))
        self.cambiar("nota", "")
        self.assertFalse(self.ficha()["revisar"])

    def test_pedidos_raros(self):
        for datos in ({"ficha": "x1"}, {"ficha": "p999999"}, {"ficha": ""}, {"ficha": "p1;"}, {"ficha": "g²"}):
            with self.subTest(datos):
                self.hacer("cambiar", 404, campo="nombre", valor="x", **datos)
        self.cambiar("id", "5", 404)
        self.cambiar("tamano", "enorme", 404)
        self.cambiar("codigo", "A", 404)  # sin decir de qué versión
        url = reverse("panel:productos_accion", args=["stock"])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(reverse("panel:productos_accion", args=["nada"])).status_code, 404)


class Varios(PruebaInventario):
    def test_stock_y_repetir_no_lo_invierte(self):
        for _ in range(2):
            r = self.hacer("stock", producto=self.p.pk, valor="0")
            self.assertEqual(r["estado"]["sin_stock"], 1)
        self.hacer("stock", 404, producto=self.p.pk, valor="x")

    def test_varias_fichas_con_sus_versiones_y_deshacer(self):
        g, a, b = self.grupo()
        r = self.hacer("stock", fichas=[self.clave, f"g{g.pk}"], valor="0")
        self.assertIn("2 productos", r["aviso"])
        self.assertEqual(Producto.objects.sin_stock().count(), 3)
        self.deshacer()
        self.assertEqual([p.codigo for p in Producto.objects.sin_stock()], ["CA-2"])

    def test_discontinuar_no_borra(self):
        self.hacer("discontinuar", fichas=self.clave, valor="1")
        self.assertTrue(self.ficha()["discontinuada"])
        self.hacer("discontinuar", fichas=self.clave, valor="0")
        self.assertFalse(self.ficha()["discontinuada"])

    def test_discontinuar_una_version_sola(self):
        g, a, b = self.grupo()
        self.hacer("discontinuar", producto=b.pk, valor="1")
        f = self.ficha(f"g{g.pk}")
        self.assertEqual((f["discontinuada"], [v["discontinuada"] for v in f["versiones"]]), (False, [False, True]))

    def test_porcentaje(self):
        sin = crear_producto("X-1", precio=None)
        claves = [self.clave, f"p{sin.pk}"]
        r = self.hacer("porcentaje", fichas=claves, valor="10")
        self.assertIn("+10 %", r["aviso"])
        self.p.refresh_from_db()
        sin.refresh_from_db()
        self.assertEqual((str(self.p.precio), sin.precio), ("4.62", None))
        self.deshacer()
        self.hacer("porcentaje", fichas=claves, valor="-7,5 %")
        self.p.refresh_from_db()
        self.assertEqual(str(self.p.precio), "3.89")  # 3,885
        for malo in ("", "0", "-100", "x", "NaN", "Infinity", "5000"):
            with self.subTest(malo):
                self.hacer("porcentaje", 400, fichas=claves, valor=malo)
        self.hacer("porcentaje", 400, fichas=f"p{sin.pk}", valor="10")


class Eliminar(PruebaInventario):
    def test_deshacer_devuelve_todo_lo_que_tenia(self):
        atributo = Atributo.objects.create(tipo_pieza=self.p.tipo_pieza, nombre="Largo")
        ValorAtributo.objects.create(producto=self.p, atributo=atributo, valor="3")
        FotoProducto.objects.create(producto=self.p, imagen=png())
        self.p.etiquetas.add(Etiqueta.objects.create(nombre="E"))
        catalogo = CatalogoGenerado.objects.create(tipo="completo", archivo="catalogos/x.pdf")
        item = ItemCatalogo.objects.create(catalogo=catalogo, producto=self.p, codigo="FR-1", nombre="P", en_stock=True, pagina=3)
        self.hacer("eliminar", ficha=self.clave)
        item.refresh_from_db()
        self.assertIsNone(item.producto)
        self.deshacer()
        item.refresh_from_db()
        self.assertEqual(item.producto, self.p)
        self.assertEqual((self.p.fotos.count(), self.p.valores.count(), self.p.etiquetas.count()), (1, 1, 1))

    def test_grupo_con_deshacer(self):
        g, a, b = self.grupo()
        FotoGrupo.objects.create(grupo=g, imagen=png())
        self.hacer("eliminar", ficha=f"g{g.pk}")
        self.assertEqual((Producto.objects.count(), GrupoVersiones.objects.count()), (1, 0))
        self.deshacer()
        self.assertEqual((g.versiones.count(), g.fotos.count()), (2, 1))

    def test_deshacer_si_el_codigo_ya_se_uso(self):
        self.hacer("eliminar", ficha=self.clave)
        crear_producto("FR-1", "Otro")
        self.assertIn("código", self.hacer("deshacer", 400)["error"])


class Versiones(PruebaInventario):
    def test_ida_y_vuelta(self):
        FotoProducto.objects.create(producto=self.p, imagen=png())
        foto = self.p.fotos.get().imagen.name
        self.cambiar("vinetas", "Una")
        g = self.hacer("con-versiones", ficha=self.clave)["ficha"]
        f = self.ficha(g)
        self.assertEqual((f["nombre"], f["vinetas"], len(f["fotos"]), len(f["versiones"])), ("Pastilla de freno", "Una", 1, 1))
        self.cambiar("version", "Metálicas", producto=self.p.pk)
        self.hacer("agregar-version", ficha=g, version="Orgánicas", codigo="FR-2", precio="5")
        nueva = Producto.objects.get(codigo="FR-2")
        self.assertEqual((nueva.nombre, nueva.tipo_pieza, str(nueva.precio)), ("Pastilla de freno", self.p.tipo_pieza, "5.00"))
        self.hacer("sin-versiones", 404, ficha=g)
        self.hacer("quitar-version", producto=nueva.pk)
        self.hacer("quitar-version", 400, producto=self.p.pk)

        r = self.hacer("sin-versiones", ficha=g)
        self.assertEqual(r["ficha"], self.clave)
        self.p.refresh_from_db()
        self.assertEqual((self.p.nombre, self.p.vinetas, self.p.version), ("Pastilla de freno Metálicas", "Una", ""))
        self.assertEqual(self.p.fotos.get().imagen.name, foto)
        self.assertFalse(GrupoVersiones.objects.exists())

        self.deshacer()
        f = self.ficha(g)
        self.assertEqual((f["versiones"][0]["version"], len(f["fotos"])), ("Metálicas", 1))
        self.assertFalse(FotoProducto.objects.exists())

    def test_quitar_version_se_deshace(self):
        g, a, b = self.grupo()
        self.hacer("quitar-version", producto=b.pk)
        self.deshacer()
        self.assertEqual(g.versiones.count(), 2)

    def test_version_nueva_necesita_nombre_y_codigo(self):
        g, a, b = self.grupo()
        for datos in ({"version": "", "codigo": "Q"}, {"version": "Q", "codigo": ""}, {"version": "Q", "codigo": "CA-1"}):
            self.hacer("agregar-version", 400, ficha=f"g{g.pk}", **datos)
        self.hacer("agregar-version", 404, ficha=self.clave, version="A", codigo="B")


class Fotos(PruebaInventario):
    def subir(self, clave, *nombres):
        return self.hacer("agregar-fotos", ficha=clave, fotos=[png(n) for n in nombres])

    def ids(self, clave):
        return [f["id"] for f in self.ficha(clave)["fotos"]]

    def test_agregar_ordenar_quitar(self):
        self.assertIn("3 fotos", self.subir(self.clave, "a.png", "b.png", "c.png")["aviso"])
        a, b, c = self.ids(self.clave)
        self.hacer("mover-foto", ficha=self.clave, foto=c, lugar=0)
        self.assertEqual(self.ids(self.clave), [c, a, b])
        self.hacer("quitar-foto", ficha=self.clave, foto=a)
        self.assertEqual(self.ids(self.clave), [c, b])
        self.deshacer()
        self.assertEqual(self.ids(self.clave), [c, a, b])
        self.subir(self.clave, "d.png")
        self.assertEqual(self.ids(self.clave)[:3], [c, a, b])

    def test_grupo_que_usaba_las_de_una_version(self):
        g, a, b = self.grupo()
        clave = f"g{g.pk}"
        for orden in range(2):
            FotoProducto.objects.create(producto=b, imagen=png(), orden=orden)
        antes = self.ids(clave)
        self.hacer("quitar-foto", ficha=clave, foto=antes[0])
        self.assertEqual((len(self.ids(clave)), g.fotos.count(), b.fotos.count()), (1, 1, 0))
        self.deshacer()
        self.assertEqual((self.ids(clave), g.fotos.count()), (antes, 0))
        self.subir(clave, "n.png")
        self.assertEqual((g.fotos.count(), b.fotos.count()), (3, 0))

    def test_rechaza_lo_que_no_es_foto(self):
        self.hacer("agregar-fotos", 400, ficha=self.clave, fotos=[png(), SimpleUploadedFile("x.png", b"no")])
        self.hacer("agregar-fotos", 400, ficha=self.clave)
        self.assertEqual(self.ids(self.clave), [])
        self.subir(self.clave, "a.png")
        for datos in ({"foto": "p999", "lugar": 0}, {"foto": self.ids(self.clave)[0], "lugar": 9}, {"lugar": 0}):
            self.hacer("mover-foto", 404, ficha=self.clave, **datos)
        self.hacer("quitar-foto", 404, ficha=self.clave)
