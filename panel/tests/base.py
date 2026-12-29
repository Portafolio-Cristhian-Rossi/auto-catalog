from django.test import TestCase

from escritorio import pendientes
from inventario.models import Producto, Sistema, TipoPieza


def crear_producto(codigo="FR-1", nombre="Pastilla de freno", sistema="Frenos", **datos):
    tipo = TipoPieza.objects.filter(sistema=Sistema.objects.get(nombre=sistema)).first()
    return Producto.objects.create(codigo=codigo, nombre=nombre, tipo_pieza=tipo, **datos)


class PruebaPanel(TestCase):
    """Con la bienvenida ya pasada y sin nada pendiente."""

    def setUp(self):
        from panel.views import marca_bienvenida

        marca_bienvenida().touch()
        self.addCleanup(marca_bienvenida().unlink, missing_ok=True)
        self.addCleanup(pendientes.archivo().unlink, missing_ok=True)
        self.addCleanup(pendientes.tomar_aviso)
