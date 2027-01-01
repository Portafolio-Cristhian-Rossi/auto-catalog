from django.conf import settings
from django.urls import reverse

from catalogos.models import DisenoCatalogo
from escritorio import actualizador, pendientes
from inventario.models import Producto, TipoPieza

# Qué botón del menú se marca según la dirección (gana el primero que coincide).
SECCIONES = [
    ("/admin/inventario/producto/", "productos"),
    ("/productos/", "productos"),
    ("/admin/catalogos/catalogogenerado/", "catalogos"),
    ("/catalogos/", "catalogos"),
    ("/admin/catalogos/disenocatalogo/", "diseno"),
    ("/estructura/", "estructura"),
    ("/admin/inventario/tipopieza/", "estructura"),
    ("/admin/inventario/sistema/", "estructura"),
    ("/admin/inventario/marca/", "estructura"),
    ("/backups/", "backups"),
    ("/configuracion/", "configuracion"),
    ("/admin/", "configuracion"),
]


def pasos():
    """Las tres cosas que tienen que estar para armar un catálogo, y qué le falta a cada una."""
    diseno = DisenoCatalogo.obtener()
    sin_identidad = (
        diseno.nombre_negocio == DisenoCatalogo._meta.get_field("nombre_negocio").default
        and not diseno.ruta_logo
    )
    return [
        {
            "clave": "estructura", "nombre": "Estructura", "url": reverse("panel:estructura"),
            "falta": "" if TipoPieza.objects.exists() else "agregar partes con sus tipos de pieza",
        },
        {
            "clave": "diseno", "nombre": "Diseño",
            "url": reverse("admin:catalogos_disenocatalogo_change", args=[1]),
            "falta": "poner el nombre o el logo del negocio" if sin_identidad else "",
        },
        {
            "clave": "productos", "nombre": "Inventario", "url": reverse("panel:productos"),
            "falta": "" if Producto.objects.activos().exists() else "cargar productos",
        },
    ]


def marco(request):
    """Lo que necesita el menú, en las pantallas propias y en las del admin.

    Van funciones y no valores: solo se consultan si la plantilla los usa.
    """
    return {
        "seccion": next((s for inicio, s in SECCIONES if request.path.startswith(inicio)), "inicio"),
        "version": settings.VERSION,
        "negocio": lambda: DisenoCatalogo.obtener().nombre_negocio,
        "pasos": pasos,
        "menu_sin_stock": lambda: Producto.objects.sin_stock().count(),
        "actualizacion_lista": lambda: actualizador.lista(),
        "aviso": pendientes.tomar_aviso,
    }
