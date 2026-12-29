from django.urls import reverse

from inventario.models import Producto

from .base import PruebaPanel, crear_producto


class Productos(PruebaPanel):
    def setUp(self):
        super().setUp()
        self.p = crear_producto(precio="4.20")
        crear_producto("RU-9", "Llanta 29", "Ruedas", en_stock=False)
        crear_producto("RU-8", "Llanta vieja", "Ruedas", estado="discontinuado", en_stock=False)

    def codigos(self, **filtros):
        r = self.client.get(reverse("panel:productos"), filtros)
        return sorted(p.codigo for p in r.context["pagina"])

    def test_filtros(self):
        self.assertEqual(self.codigos(), ["FR-1", "RU-9"])
        self.assertEqual(self.codigos(q="fr-1"), ["FR-1"])
        self.assertEqual(self.codigos(q="pastilla"), ["FR-1"])
        self.assertEqual(self.codigos(q="llanta 29"), ["RU-9"])
        self.assertEqual(self.codigos(ver="sin-stock"), ["RU-9"])
        self.assertEqual(self.codigos(ver="discontinuados"), ["RU-8"])
        self.assertEqual(self.codigos(parte=self.p.tipo_pieza.sistema_id), ["FR-1"])

    def test_parametros_raros_no_rompen(self):
        self.assertEqual(self.codigos(parte="abc", ver="nada", pagina="zz"), ["FR-1", "RU-9"])

    def test_precio_con_coma(self):
        self.assertContains(self.client.get(reverse("panel:productos")), "US$ 4,20")

    def test_cambia_el_stock_y_repetir_no_lo_invierte(self):
        url = reverse("panel:stock", args=[self.p.pk])
        for _ in range(2):
            self.assertEqual(self.client.post(url, {"en_stock": "0"}).json(), {"en_stock": False, "sin_stock": 2})
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url, {"en_stock": "x"}).status_code, 400)

    def guardar(self, producto=None, **cambios):
        url = (reverse("admin:inventario_producto_change", args=[producto.pk]) if producto
               else reverse("admin:inventario_producto_add"))
        datos = {"codigo": "NU-1", "nombre": "Nuevo", "tipo_pieza": self.p.tipo_pieza_id, "precio": "3,50",
                 "en_stock": "on", "estado": "activo", "fecha_alta": "29/12/2026", "tamano_ficha": "auto",
                 "vinetas": "", "version": "", "nota_revision": ""}
        for prefijo in ("fotos", "valores"):
            datos |= {f"{prefijo}-TOTAL_FORMS": 0, f"{prefijo}-INITIAL_FORMS": 0}
        return self.client.post(url, datos | cambios)

    def test_guardar_vuelve_a_productos(self):
        self.assertRedirects(self.guardar(), reverse("panel:productos"))
        self.assertEqual(str(Producto.objects.get(codigo="NU-1").precio), "3.50")
        self.assertRedirects(self.guardar(self.p, codigo="FR-1"), reverse("panel:productos"))

    def test_error_en_mas_opciones_la_deja_abierta(self):
        self.assertContains(self.guardar(fecha_alta="ayer"), '<details class="mas-opciones" open>')
        self.assertContains(self.guardar(nombre=""), '<details class="mas-opciones">')

    def test_tipos_agrupados_por_parte(self):
        r = self.client.get(reverse("admin:inventario_producto_add"))
        self.assertContains(r, '<optgroup label="Frenos">')
