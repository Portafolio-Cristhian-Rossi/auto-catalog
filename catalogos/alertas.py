"""Lo que hay que mirar: qué cambió desde que se emitió un catálogo (el PDF es fijo, el
inventario no) y cómo están los backups."""

from dataclasses import dataclass

from django.db.models import Max
from django.utils import timezone
from django.utils.formats import number_format

from inventario.models import Producto
from respaldos import respaldo
from respaldos.models import ConfiguracionRespaldos

from .models import CatalogoGenerado, ItemCatalogo

# Más días que esto sin backup y se avisa en rojo.
DIAS_SIN_BACKUP_TOLERADOS = 2


@dataclass
class Cambio:
    item: ItemCatalogo
    motivo: str
    grave: bool  # sin stock, discontinuado o borrado: algo que el cliente no puede comprar


def cambios(catalogo):
    """Productos del catálogo cuyo estado, stock o precio ya no es el que se publicó."""
    resultado = []
    for item in catalogo.items.select_related("producto"):
        p = item.producto
        if p is None:
            resultado.append(Cambio(item, "se borró del inventario", True))
            continue
        if p.estado != Producto.Estado.ACTIVO:
            resultado.append(Cambio(item, "discontinuado", True))
        elif item.en_stock and not p.en_stock:
            resultado.append(Cambio(item, "ahora está sin stock", True))
        elif not item.en_stock and p.en_stock:
            resultado.append(Cambio(item, "volvió a haber stock", False))
        de_hoy = catalogo.precio_publicado(p.precio)
        if item.precio != de_hoy:
            resultado.append(Cambio(item, f"precio: {precio(item.precio)} → {precio(de_hoy)}", False))
    return resultado


def precio(valor):
    return "sin precio" if valor is None else f"US$ {number_format(valor, 2)}"


def productos_que_faltan(catalogo):
    """Productos que hoy entrarían en el catálogo y no están (dados de alta después)."""
    from .generador import consulta_de_productos

    incluidos = set(catalogo.items.values_list("producto_id", flat=True))
    hoy = consulta_de_productos(catalogo).prefetch_related(None)
    return [p for p in hoy if p.pk not in incluidos]


def catalogos_vigentes():
    """El último catálogo de cada tipo: es el que está circulando."""
    ultimos = (
        CatalogoGenerado.objects.values("tipo").annotate(ultimo=Max("generado")).order_by("tipo")
    )
    return [
        CatalogoGenerado.objects.filter(tipo=u["tipo"], generado=u["ultimo"]).first()
        for u in ultimos
    ]


@dataclass
class EstadoCatalogo:
    catalogo: CatalogoGenerado
    cambios: list
    faltan: list

    @property
    def desactualizado(self):
        return bool(self.cambios or self.faltan)

    @property
    def graves(self):
        return [c for c in self.cambios if c.grave]

    @property
    def resumen(self):
        partes = []
        sin_stock = sum(c.motivo == "ahora está sin stock" for c in self.cambios)
        if sin_stock:
            partes.append(f"{sin_stock} ahora sin stock")
        otros_graves = len(self.graves) - sin_stock
        if otros_graves:
            partes.append(f"{otros_graves} discontinuados o borrados")
        precios = sum(c.motivo.startswith("precio") for c in self.cambios)
        if precios:
            partes.append(f"{precios} con otro precio")
        volvieron = sum(c.motivo == "volvió a haber stock" for c in self.cambios)
        if volvieron:
            partes.append(f"{volvieron} con stock de nuevo")
        if self.faltan:
            partes.append(f"{len(self.faltan)} que hoy entrarían y no están")
        return ", ".join(partes)


def estado(catalogo):
    return EstadoCatalogo(catalogo, cambios(catalogo), productos_que_faltan(catalogo))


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
