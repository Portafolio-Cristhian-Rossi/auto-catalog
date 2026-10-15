"""Resumen de la pantalla de inicio: qué falta, qué catálogo quedó viejo, qué revisar."""

from django import template

from django.utils import timezone

from inventario.models import Producto
from respaldos import respaldo
from respaldos.models import ConfiguracionRespaldos

from .. import alertas
from ..models import DisenoCatalogo

# Más días que esto sin backup y la tarjeta se pone en rojo.
DIAS_SIN_BACKUP_TOLERADOS = 2

register = template.Library()

MAXIMO_EN_LISTA = 10


def estado_backups():
    configuracion = ConfiguracionRespaldos.obtener()
    # Si eligió una carpeta y no existe, lo más probable es que el disco no esté
    # conectado. La carpeta por defecto, en cambio, se crea con el primer backup.
    accesible = configuracion.usa_carpeta_por_defecto or configuracion.carpeta_destino.exists()
    try:
        ultimo = respaldo.ultimo() if accesible else None
    except OSError:
        ultimo, accesible = None, False
    dias = (timezone.localdate() - ultimo.fecha.date()).days if ultimo else None
    if not accesible or ultimo is None or dias > DIAS_SIN_BACKUP_TOLERADOS:
        color = "mal"
    elif configuracion.usa_carpeta_por_defecto:
        color = "ojo"
    else:
        color = "bien"
    return {
        "backup_ultimo": ultimo,
        "backup_dias": dias,
        "backup_accesible": accesible,
        "backup_carpeta": configuracion.carpeta_destino,
        "backup_carpeta_por_defecto": configuracion.usa_carpeta_por_defecto,
        "color_backups": color,
    }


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
        **estado_backups(),
        "csrf_token": context.get("csrf_token"),
        "portada_por_defecto": DisenoCatalogo.obtener().portada_id,
        "catalogos": catalogos,
        "color_catalogos": color,
        "sin_stock": sin_stock[:MAXIMO_EN_LISTA],
        "total_sin_stock": sin_stock.count(),
        "total_revisar": Producto.objects.filter(revisar=True).count(),
        "total_productos": Producto.objects.activos().count(),
    }
