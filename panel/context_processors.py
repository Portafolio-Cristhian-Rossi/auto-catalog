from django.conf import settings

from catalogos.models import DisenoCatalogo
from escritorio import actualizador, pendientes
from inventario.models import Producto

# Qué botón del menú se marca según la dirección (gana el primero que coincide).
SECCIONES = [
    ("/admin/inventario/producto/", "productos"),
    ("/productos/", "productos"),
    ("/admin/catalogos/catalogogenerado/", "catalogos"),
    ("/catalogos/", "catalogos"),
    ("/admin/catalogos/disenocatalogo/", "diseno"),
    ("/backups/", "backups"),
    ("/configuracion/", "configuracion"),
    ("/admin/", "configuracion"),
]


def marco(request):
    """Lo que necesita el menú, en las pantallas propias y en las del admin.

    Van funciones y no valores: solo se consultan si la plantilla los usa.
    """
    return {
        "seccion": next((s for inicio, s in SECCIONES if request.path.startswith(inicio)), "inicio"),
        "version": settings.VERSION,
        "negocio": lambda: DisenoCatalogo.obtener().nombre_negocio,
        "menu_sin_stock": lambda: Producto.objects.sin_stock().count(),
        "actualizacion_lista": lambda: actualizador.lista(),
        "aviso": pendientes.tomar_aviso,
    }
