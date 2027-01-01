import json

from django.urls import reverse

from inventario.models import Producto, Sistema, TipoPieza

from .base import PruebaPanel, crear_producto


class Partes(PruebaPanel):
    def setUp(self):
        super().setUp()
        self.frenos = Sistema.objects.get(nombre="Frenos")
        self.ruedas = Sistema.objects.get(nombre="Ruedas")

    def agregar(self, **datos):
        return self.client.post(reverse("panel:agregar_parte"), datos, follow=True)

    def accion(self, accion, clase, objeto, **datos):
        return self.client.post(reverse(f"panel:{accion}_parte", args=[clase, objeto.pk]), datos, follow=True)

    def orden(self):
        return [[p.pk, [h.pk for h in p.tipos.order_by("orden")]] for p in Sistema.objects.all()]

    def ordenar(self, orden):
        return self.client.post(reverse("panel:ordenar_partes"), {"orden": json.dumps(orden)})

    def test_agregar_parte_e_hijo_van_al_final(self):
        self.agregar(nombre="  Suspensión ")
        nueva = Sistema.objects.last()
        self.assertEqual(nueva.nombre, "Suspensión")
        self.assertContains(self.agregar(nombre="Horquillas", parte=nueva.pk), "Horquillas")
        self.assertEqual(nueva.tipos.get().nombre, "Horquillas")

    def test_no_acepta_nombres_repetidos_ni_vacios(self):
        antes = Sistema.objects.count()
        self.assertContains(self.agregar(nombre="FRENOS"), "Ya existe")
        self.assertContains(self.agregar(nombre=" "), "Escribí un nombre")
        self.assertEqual(Sistema.objects.count(), antes)
        r = self.accion("renombrar", "parte", self.frenos, nombre="ruedas")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Ya existe", r.json()["error"])

    def test_renombrar(self):
        self.accion("renombrar", "parte", self.frenos, nombre="Frenado")
        self.frenos.refresh_from_db()
        self.assertEqual(self.frenos.nombre, "Frenado")
        # Cambiar solo una mayúscula de su propio nombre no es repetirlo.
        self.assertEqual(self.accion("renombrar", "parte", self.frenos, nombre="FRENADO").status_code, 200)

    def test_no_borra_lo_que_tiene_productos(self):
        p = crear_producto(estado="discontinuado")
        self.assertContains(self.accion("borrar", "parte", self.frenos), "tiene 1 producto,")
        self.assertContains(self.accion("borrar", "hijo", p.tipo_pieza), "tiene 1 producto,")
        self.assertTrue(Producto.objects.filter(pk=p.pk, tipo_pieza__sistema=self.frenos).exists())

    def test_borra_una_parte_vacia_con_sus_hijos(self):
        self.accion("borrar", "parte", self.ruedas)
        self.assertFalse(Sistema.objects.filter(nombre="Ruedas").exists())
        self.assertFalse(TipoPieza.objects.filter(sistema_id=self.ruedas.pk).exists())

    def test_ordenar_y_pasar_un_hijo_con_sus_productos(self):
        p = crear_producto()
        orden = self.orden()[::-1]
        for parte, hijos in orden:
            if parte == self.frenos.pk:
                hijos.remove(p.tipo_pieza_id)
            if parte == self.ruedas.pk:
                hijos.insert(0, p.tipo_pieza_id)
        r = self.ordenar(orden)
        self.assertEqual(r.json()["cantidades"][str(self.ruedas.pk)], 1)
        self.assertEqual(self.orden(), orden)
        p.refresh_from_db()
        self.assertEqual(p.tipo_pieza.sistema, self.ruedas)

    def test_ordenar_no_pisa_una_lista_que_cambio(self):
        orden = self.orden()
        Sistema.objects.create(nombre="Nueva", orden=99)
        self.assertEqual(self.ordenar(orden).status_code, 409)
        self.assertEqual(self.ordenar("no es una lista").status_code, 400)

    def test_ordenar_no_junta_dos_hijos_con_el_mismo_nombre(self):
        a = TipoPieza.objects.create(sistema=self.frenos, nombre="Varios", orden=90)
        TipoPieza.objects.create(sistema=self.ruedas, nombre="varios", orden=90)
        orden = self.orden()
        for parte, hijos in orden:
            if parte == self.frenos.pk:
                hijos.remove(a.pk)
            if parte == self.ruedas.pk:
                hijos.append(a.pk)
        self.assertIn("ya tiene", self.ordenar(orden).json()["error"])
        a.refresh_from_db()
        self.assertEqual(a.sistema, self.frenos)

    def test_ubicar_en_la_bici_llega_con_la_parte_activada(self):
        nueva = Sistema.objects.create(nombre="Suspensión", orden=99)
        url = reverse("admin:catalogos_bosquejo")
        marcada = f'data-mostrar="{nueva.pk}" checked'
        self.assertNotContains(self.client.get(url), marcada)
        self.assertContains(self.client.get(f"{url}?parte={nueva.pk}"), marcada)
