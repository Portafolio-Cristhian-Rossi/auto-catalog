import json

from catalogos.models import CatalogoGenerado, DisenoCatalogo, Imagen
from catalogos.tests.test_opciones import borrar_pdf, imprimir_de_mentira
from inventario.models import GrupoVersiones, Sistema

from .base import PruebaPanel, crear_producto
from .test_diseno import foto

OPCIONES = {"dias": 30, "partes": [], "marca": None, "sacados": [], "precios": "con", "ajuste": 0,
            "portada": True, "indice": True, "aperturas": True}


class PruebaCatalogos(PruebaPanel):
    def setUp(self):
        super().setUp()
        self.impresora = imprimir_de_mentira(self)
        self.producto = crear_producto("FR-1", precio=10)

    def datos(self, opciones=None, **cambios):
        return json.dumps({
            "tipo": "completo", "titulo": "", "sin_stock": False, "portada": None, "base": None,
            "retoques": {}, "pagina": 1, "opciones": OPCIONES | (opciones or {}),
        } | cambios)

    def hacer(self, accion, codigo=200, **datos):
        r = self.client.post(f"/catalogos/{accion}/guardar/", datos)
        self.assertEqual(r.status_code, codigo, r.content)
        return r.json()

    def generar(self, opciones=None, **cambios):
        pk = self.hacer("generar", datos=self.datos(opciones, **cambios))["ficha"]
        return borrar_pdf(self, CatalogoGenerado.objects.get(pk=pk))

    def ver(self, codigo=200, opciones=None, **cambios):
        r = self.client.post("/catalogos/vista/", {"datos": self.datos(opciones, **cambios)})
        self.assertEqual(r.status_code, codigo, r.content)
        return r.json()


class Vista(PruebaCatalogos):
    def test_paginas_y_productos_antes_de_generar(self):
        r = self.ver(pagina=99)
        self.assertEqual((r["pagina"], r["paginas"], r["productos"], r["es"]), (4, 4, 1, "productos"))
        self.assertEqual(self.ver(pagina="productos")["pagina"], 4)
        self.assertFalse(CatalogoGenerado.objects.exists())

    def test_sin_productos_lo_dice_y_deja_volver_a_ponerlos(self):
        r = self.ver(opciones={"sacados": [self.producto.pk]})
        self.assertEqual((r["productos"], r["html"]), (0, ""))
        self.assertEqual(r["fichas"][0]["ids"], [self.producto.pk])

    def test_un_grupo_se_saca_entero(self):
        grupo = GrupoVersiones.objects.create(nombre="Grupo")
        ids = {crear_producto(c, grupo=grupo, version=c).pk for c in ("FR-2", "FR-3")}
        fichas = self.ver()["fichas"]
        self.assertEqual(len(fichas), 2)
        self.assertIn(ids, [set(f["ids"]) for f in fichas])

    def test_lo_que_no_se_entiende_se_rechaza(self):
        for mal in ({"opciones": {"ajuste": 999}}, {"opciones": {"precios": "gratis"}}, {"opciones": {"partes": ["x"]}},
                    {"opciones": {"dias": True}}, {"tipo": "otro"}, {"retoques": {"color_fondo": "rojo;}"}},
                    {"retoques": {"whatsapp": "1"}}):
            with self.subTest(mal):
                self.assertTrue(self.ver(400, **mal)["error"])
        self.assertEqual(self.client.post("/catalogos/vista/", {"datos": "{"}).status_code, 400)


class Generar(PruebaCatalogos):
    def test_guarda_opciones_y_diseno_con_los_retoques(self):
        frenos = Sistema.objects.get(nombre="Frenos").pk
        c = self.generar({"partes": [frenos], "precios": "ajuste", "ajuste": -10}, tipo="seleccion",
                         titulo=" Oferta ", retoques={"letra": "georgia"})
        self.assertEqual((str(c), c.opciones["ajuste"], c.diseno["campos"]["letra"]), ("Oferta", -10, "georgia"))
        self.assertEqual(c.items.get().precio, 9)
        self.assertEqual(DisenoCatalogo.obtener().letra, "segoe")

    def test_sin_productos_avisa_y_no_guarda(self):
        r = self.hacer("generar", 400, datos=self.datos(tipo="seleccion"))
        self.assertIn("No hay productos", r["error"])
        self.assertFalse(CatalogoGenerado.objects.exists())

    def test_igual_con_los_productos_de_hoy(self):
        c = self.generar({"precios": "sin", "indice": False}, titulo="Talleres", retoques={"borde": "color"})
        crear_producto("FR-2")
        self.assertEqual(self.hacer("borrar", 404, catalogo="999")["error"], "Eso cambió en otra ventana.")
        nuevo = borrar_pdf(self, CatalogoGenerado.objects.get(pk=self.hacer("igual", catalogo=c.pk)["ficha"]))
        self.assertEqual((nuevo.titulo, nuevo.opciones, nuevo.diseno), (c.titulo, c.opciones, c.diseno))
        self.assertEqual((c.items.count(), nuevo.items.count()), (1, 2))

    def test_uno_de_antes_de_guardar_el_diseno(self):
        viejo = CatalogoGenerado.objects.create(tipo="novedades")
        nuevo = borrar_pdf(self, CatalogoGenerado.objects.get(pk=self.hacer("igual", catalogo=viejo.pk)["ficha"]))
        self.assertEqual(nuevo.paginas, 2)
        self.assertTrue(nuevo.diseno)
        self.hacer("adoptar", 400, catalogo=viejo.pk)
        self.assertEqual(self.client.get(f"/catalogos/{viejo.pk}/pagina/0/").status_code, 404)


class Lista(PruebaCatalogos):
    def test_detalle_paginas_y_tapa(self):
        c = self.generar()
        crear_producto("FR-2", "Otra")
        r = self.client.get(f"/catalogos/{c.pk}/detalle/").json()
        self.assertEqual([p["codigo"] for p in r["productos"]], ["FR-1"])
        self.assertEqual([(x["codigo"], x["motivo"]) for x in r["cambios"]], [("FR-2", "hoy entraría y no está")])
        for n, codigo in ((0, 200), (1, 200), (4, 200), (5, 404)):
            self.assertEqual(self.client.get(f"/catalogos/{c.pk}/pagina/{n}/").status_code, codigo)

    def test_borrar_se_deshace_con_sus_productos(self):
        c = self.generar()
        self.assertEqual(self.hacer("borrar", catalogo=c.pk)["estado"]["catalogos"], [])
        r = self.hacer("deshacer")["estado"]["catalogos"]
        self.assertEqual([(x["id"], x["productos"], bool(x["pdf"])) for x in r], [(c.pk, 1, True)])

    def test_usar_su_diseno_se_deshace_de_los_dos_lados(self):
        frenos = Sistema.objects.get(nombre="Frenos")
        tapa = Imagen.objects.create(nombre="Tapa", imagen=foto())
        DisenoCatalogo.obtener().aperturas.create(sistema=frenos, imagen=tapa)
        c = self.generar(portada=tapa.pk, retoques={"color_principal": "#0b5f8d"})
        DisenoCatalogo.obtener().aperturas.all().delete()
        for deshacer in ("/catalogos/deshacer/guardar/", "/diseno/deshacer/guardar/"):
            with self.subTest(deshacer):
                self.assertTrue(self.hacer("adoptar", catalogo=c.pk)["deshacer"])
                d = DisenoCatalogo.obtener()
                self.assertEqual((d.color_principal, d.portada, d.aperturas.count()), ("#0b5f8d", tapa, 1))
                self.assertEqual(self.client.post(deshacer).status_code, 200)
                d = DisenoCatalogo.obtener()
                self.assertEqual((d.color_principal, d.portada, d.aperturas.count()), ("#d62828", None, 0))
