"""Resumen de la pantalla de inicio: qué falta, qué catálogo quedó viejo, qué revisar."""

from django import template

from inventario.models import Producto

from .. import alertas

register = template.Library()

MAXIMO_EN_LISTA = 10


@register.inclusion_tag("catalogos/panel_inicio.html", takes_context=True)
def panel_inicio(context):
    sin_stock = Producto.objects.sin_stock().select_related("tipo_pieza").order_by("nombre")
    catalogos = [alertas.estado(c) for c in alertas.catalogos_vigentes()]
    if any(e.graves for e in catalogos):
        color = "mal"  # circula un catálogo con algo que no se puede vender
    elif not catalogos or any(e.desactualizado for e in catalogos):
        color = "ojo"
    else:
        color = "bien"
    return {
        "csrf_token": context.get("csrf_token"),
        "catalogos": catalogos,
        "color_catalogos": color,
        "sin_stock": sin_stock[:MAXIMO_EN_LISTA],
        "total_sin_stock": sin_stock.count(),
        "total_revisar": Producto.objects.filter(revisar=True).count(),
        "total_productos": Producto.objects.activos().count(),
    }
