from inventario.models import Sistema

from .base import PruebaPanel, crear_producto


class Inicio(PruebaPanel):
    def test_cuenta_sin_stock_por_parte(self):
        crear_producto(en_stock=False)
        crear_producto("FR-2", en_stock=False, estado="discontinuado")
        partes = {p.nombre: p.sin_stock for p in self.client.get("/").context["partes"]}
        self.assertEqual(partes["Frenos"], 1)
        self.assertEqual(partes["Ruedas"], 0)

    def test_parte_sin_punto_en_la_bici_igual_aparece(self):
        Sistema.objects.create(nombre="Eléctricas")
        self.assertContains(self.client.get("/"), "Eléctricas")

    def test_el_admin_usa_el_mismo_menu(self):
        for url in ("/", "/admin/inventario/marca/", "/admin/catalogos/disenocatalogo/1/change/"):
            self.assertContains(self.client.get(url), 'class="menu-panel"')

    def test_la_portada_del_admin_lleva_al_inicio(self):
        self.assertRedirects(self.client.get("/admin/"), "/")

    def test_menu_muestra_el_nombre_del_negocio(self):
        self.assertContains(self.client.get("/"), "Mi bicicletería")
