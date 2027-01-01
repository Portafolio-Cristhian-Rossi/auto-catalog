from django.conf import settings
from django.urls import reverse

from catalogos.models import DisenoCatalogo
from escritorio import actualizador, pendientes
from inventario.models import Producto, TipoPieza

# A dónde se vuelve desde la lista y desde la ficha de cada cosa del admin.
VOLVER = {
    "catalogogenerado": ("panel:catalogos", "panel:catalogos"),
    "marca": ("panel:estructura_marcas", "panel:estructura_marcas"),
    "sistema": ("panel:estructura_partes", "panel:estructura_partes"),
    "tipopieza": ("panel:estructura_partes", "panel:estructura_partes"),
    "imagen": ("panel:configuracion", "admin:catalogos_imagen_changelist"),
    "etiqueta": ("panel:configuracion", "admin:inventario_etiqueta_changelist"),
}

# Qué botón del menú se marca según la dirección (gana el primero que coincide).
SECCIONES = [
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
            "clave": "estructura", "icono": "estructura", "nombre": "Estructura", "url": reverse("panel:estructura"),
            "falta": "" if TipoPieza.objects.exists() else "agregar partes con sus tipos de pieza",
        },
        {
            "clave": "diseno", "icono": "diseno", "nombre": "Diseño",
            "url": reverse("admin:catalogos_disenocatalogo_change", args=[1]),
            "falta": "poner el nombre o el logo del negocio" if sin_identidad else "",
        },
        {
            "clave": "productos", "icono": "producto", "nombre": "Inventario", "url": reverse("panel:productos"),
            "falta": "" if Producto.objects.activos().exists() else "cargar productos",
        },
    ]


def volver(request):
    """La dirección del "Volver" de una pantalla del admin; vacía si ya está en el menú."""
    ruta = request.resolver_match
    if ruta is None or "admin" not in ruta.namespaces:
        return ""
    pk = ruta.kwargs.get("object_id")
    app, _, resto = (ruta.url_name or "").partition("_")
    modelo, _, pantalla = resto.rpartition("_")
    if pantalla in ("delete", "history"):
        return reverse(f"admin:{app}_{modelo}_change", args=[pk])
    if modelo == "disenocatalogo":
        return ""
    lista, ficha = VOLVER.get(modelo, ("panel:inicio", "panel:inicio"))
    url = reverse(lista if pantalla == "changelist" else ficha)
    if modelo == "tipopieza" and pk:
        tipo = TipoPieza.objects.filter(pk=pk).first()
        url += f"?parte={tipo.sistema_id}" if tipo else ""
    return url


def marco(request):
    """Lo que necesita el menú, en las pantallas propias y en las del admin.

    Van funciones y no valores: solo se consultan si la plantilla los usa.
    """
    return {
        "seccion": next((s for inicio, s in SECCIONES if request.path.startswith(inicio)), "inicio"),
        "version": settings.VERSION,
        "negocio": lambda: DisenoCatalogo.obtener().nombre_negocio,
        "pasos": pasos,
        "volver": lambda: volver(request),
        "menu_sin_stock": lambda: Producto.objects.sin_stock().count(),
        "actualizacion_lista": lambda: actualizador.lista(),
        "aviso": pendientes.tomar_aviso,
    }
