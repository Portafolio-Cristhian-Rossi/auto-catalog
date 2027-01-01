"""Estructura: la bici con sus recuadros, las partes con sus tipos de pieza y las marcas.

Las tres pantallas comparten plantilla y javascript. Cada cambio se guarda al momento con
una acción (ver ACCIONES), que responde cómo quedó todo; la pantalla se dibuja con eso.
"""

from django.contrib.admin.utils import NestedObjects
from django.core import serializers
from django.core.exceptions import ValidationError
from django.db import IntegrityError, router, transaction
from django.db.models import Count, Prefetch
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from catalogos import dibujos
from catalogos.models import Dibujo, DisenoCatalogo
from inventario.models import FotoProducto, Marca, Producto, Sistema, TipoPieza

MODELOS = {"parte": Sistema, "tipo": TipoPieza, "marca": Marca, "dibujo": Dibujo}


@require_GET
def pantalla(request, cual):
    return render(request, "panel/estructura.html", {
        "cual": cual, "estado": estado(),
    })


def estado():
    diseno = DisenoCatalogo.obtener()
    puntos = {p.sistema_id: p for p in diseno.dibujo.puntos.all()}
    tipos = TipoPieza.objects.annotate(cantidad=Count("productos")).order_by("orden", "nombre")
    guardados = list(Dibujo.objects.all())
    return {
        "partes": [
            _parte(s, puntos.get(s.pk))
            for s in Sistema.objects.prefetch_related(Prefetch("tipos", tipos, to_attr="con_cantidad"))
        ],
        "marcas": [
            {"id": m.pk, "nombre": m.nombre, "cantidad": m.cantidad, "logo": m.logo.url if m.logo else ""}
            for m in Marca.objects.annotate(cantidad=Count("producto"))
        ],
        "dibujos": [
            {"id": d.pk, "nombre": d.nombre, "url": d.url, "proporcion": d.proporcion}
            for d in guardados if not d.borrado
        ],
        "en_uso": diseno.dibujo_id,
        "para_reponer": sum(1 for d in guardados if d.borrado and d.incluido),
    }


def _parte(sistema, punto):
    return {
        "id": sistema.pk,
        "nombre": sistema.nombre,
        "foto": _foto_de(sistema),
        "recuadro": punto and {
            "x": punto.etiqueta_x, "y": punto.etiqueta_y, "px": punto.parte_x, "py": punto.parte_y,
        },
        "tipos": [
            {
                "id": t.pk, "nombre": t.nombre, "cantidad": t.cantidad,
                "medidas": reverse("admin:inventario_tipopieza_change", args=[t.pk]),
            }
            for t in sistema.con_cantidad
        ],
    }


def _foto_de(sistema):
    """Foto de un producto de la parte, como la que lleva el recuadro en el PDF."""
    foto = (
        FotoProducto.objects.filter(
            producto__tipo_pieza__sistema=sistema, producto__estado=Producto.Estado.ACTIVO
        )
        .order_by("producto__tipo_pieza__orden", "producto__nombre", "orden")
        .first()
    )
    return foto.imagen.url if foto else ""


# --- Deshacer: solo lo último ----------------------------------------------------------


def _recordar(request, objetos):
    """Cómo están esos objetos ahora, para volver a guardarlos así."""
    request.deshacer = serializers.serialize("json", objetos)


def deshacer(request, datos):
    guardado = request.session.get("deshacer")
    if not guardado:
        raise ValidationError("Ya no se puede deshacer.")
    try:
        with transaction.atomic():
            for o in serializers.deserialize("json", guardado):
                o.save()
    except IntegrityError:
        raise ValidationError("No se puede deshacer: ya hay otra cosa con ese nombre.")
    return "Listo, quedó como estaba."


# --- Acciones: reciben lo que mandó la pantalla y devuelven el aviso ----------------------


def _objeto(datos, clase=None, campo="id"):
    modelo = MODELOS.get(clase or datos.get("clase"))
    pk = datos.get(campo, "")
    if modelo is None or not pk.isdecimal() or len(pk) > 15:
        raise Http404
    return get_object_or_404(modelo, pk=pk)


def _nombre(datos, modelo, parte=None, menos=None):
    """El nombre escrito, ya revisado. parte: la del tipo de pieza."""
    nombre = " ".join(datos.get("nombre", "").split())
    if not nombre:
        raise ValidationError("Escribí un nombre.")
    if len(nombre) > modelo._meta.get_field("nombre").max_length:
        raise ValidationError("El nombre es demasiado largo.")
    if modelo is not Dibujo:
        _sin_repetir(nombre, modelo, parte, menos)
    return nombre


def _sin_repetir(nombre, modelo, parte=None, menos=None):
    otros = modelo.objects.exclude(pk=menos)
    if modelo is TipoPieza:
        otros = otros.filter(sistema=parte)
    # En Python: SQLite no iguala mayúsculas con tilde.
    if nombre.casefold() in {n.casefold() for n in otros.values_list("nombre", flat=True)}:
        raise ValidationError(f"Ya existe “{nombre}”" + (f" en {parte}." if parte else "."))


def _al_final(hermanos):
    return max(hermanos.values_list("orden", flat=True), default=0) + 1


def _porcentaje(valor):
    try:
        return min(100.0, max(0.0, float(valor)))
    except ValueError:
        raise ValidationError("No se entendió la posición.")


def agregar(request, datos):
    clase = datos.get("clase")
    if clase == "tipo":
        parte = _objeto(datos, "parte", "parte")
        nombre = _nombre(datos, TipoPieza, parte)
        TipoPieza.objects.create(nombre=nombre, sistema=parte, orden=_al_final(parte.tipos))
    elif clase == "marca":
        nombre = _nombre(datos, Marca)
        Marca.objects.create(nombre=nombre)
    elif clase == "parte":
        nombre = _nombre(datos, Sistema)
        parte = Sistema.objects.create(nombre=nombre, orden=_al_final(Sistema.objects))
        if datos.get("x"):
            dibujos.ubicar(
                DisenoCatalogo.obtener().dibujo, parte, _porcentaje(datos["x"]), _porcentaje(datos.get("y", ""))
            )
            return f"{nombre} está en la imagen. Arrastralo a su lugar."
        return f"{nombre} se agregó. Podés ponerla en la imagen desde “La bici”."
    else:
        raise Http404
    return f"{nombre} se agregó."


def renombrar(request, datos):
    objeto = _objeto(datos)
    objeto.nombre = _nombre(datos, type(objeto), getattr(objeto, "sistema", None), menos=objeto.pk)
    objeto.save(update_fields=["nombre"])
    return f"Guardado: {objeto.nombre}"


def borrar(request, datos):
    objeto = _objeto(datos)
    if isinstance(objeto, Dibujo):
        if objeto == DisenoCatalogo.obtener().dibujo:
            raise ValidationError("Ese dibujo está en uso: elegí otro antes de borrarlo.")
        _recordar(request, [objeto])
        objeto.borrado = True
        objeto.save(update_fields=["borrado"])
        return f"Se borró {objeto.nombre}."
    de = {"tipo": "tipo_pieza", "parte": "tipo_pieza__sistema", "marca": "marca"}[datos["clase"]]
    cantidad = Producto.objects.filter(**{de: objeto}).count()
    if cantidad:
        raise ValidationError(
            f"No se puede borrar {objeto.nombre}: tiene {cantidad} "
            f"producto{'s' if cantidad > 1 else ''}, contando los discontinuados."
        )
    # Los tipos van primero: una parte con tipos no se deja borrar.
    tipos = list(objeto.tipos.all()) if isinstance(objeto, Sistema) else []
    antes = _con_dependientes(tipos)
    TipoPieza.objects.filter(pk__in=[t.pk for t in tipos]).delete()
    _recordar(request, [*antes, *_con_dependientes([objeto])])
    objeto.delete()
    return f"Se borró {objeto.nombre}."


def _con_dependientes(objetos):
    """Los objetos y todo lo que se borra con ellos (medidas, recuadros, imagen de sección)."""
    recolector = NestedObjects(using=router.db_for_write(Sistema))
    recolector.collect(objetos)
    return [o for grupo in recolector.data.values() for o in grupo]


def mover(request, datos):
    objeto = _objeto(datos)
    if not isinstance(objeto, (Sistema, TipoPieza)):
        raise Http404
    hermanos = Sistema.objects.all() if isinstance(objeto, Sistema) else objeto.sistema.tipos.order_by("orden", "nombre")
    lista = list(hermanos)
    i = lista.index(objeto)
    j = i + (-1 if datos.get("hacia") == "arriba" else 1)
    if 0 <= j < len(lista):
        lista[i], lista[j] = lista[j], lista[i]
        for orden, o in enumerate(lista, 1):
            o.orden = orden
        type(objeto).objects.bulk_update(lista, ["orden"])
    return ""


def pasar(request, datos):
    tipo, parte = _objeto(datos, "tipo"), _objeto(datos, "parte", "parte")
    _sin_repetir(tipo.nombre, TipoPieza, parte, menos=tipo.pk)
    _recordar(request, [tipo])
    tipo.sistema, tipo.orden = parte, _al_final(parte.tipos)
    tipo.save(update_fields=["sistema", "orden"])
    return f"{tipo.nombre} pasó a {parte}, con sus productos."


def ubicar(request, datos):
    punto = [_porcentaje(datos[c]) if datos.get(c) else None for c in ("px", "py")]
    if None in punto:
        punto = [None, None]
    _, nuevo = dibujos.ubicar(
        DisenoCatalogo.obtener().dibujo, parte := _objeto(datos, "parte"),
        _porcentaje(datos.get("x", "")), _porcentaje(datos.get("y", "")), *punto,
    )
    return f"{parte} está en la imagen. Arrastralo a su lugar." if nuevo else ""


def sacar(request, datos):
    parte = _objeto(datos, "parte")
    puntos = DisenoCatalogo.obtener().dibujo.puntos.filter(sistema=parte)
    _recordar(request, list(puntos))
    puntos.delete()
    return f"{parte} ya no está en la imagen. La parte y sus productos siguen."


def usar_dibujo(request, datos):
    dibujo = _objeto(datos, "dibujo")
    estrena = not dibujo.usado
    dibujos.usar(DisenoCatalogo.obtener(), dibujo)
    if estrena:
        return f"Ahora se usa “{dibujo}”. Si algún punto no cae en su lugar, arrastralo."
    return f"Ahora se usa “{dibujo}”, con los recuadros donde los habías dejado."


def agregar_dibujo(request, datos):
    dibujo = dibujos.agregar(request.FILES.get("archivo"))
    return f"{dibujo} se agregó. Tocá “Usar este” para ponerlo."


def reponer_dibujos(request, datos):
    Dibujo.objects.filter(borrado=True).exclude(incluido="").update(borrado=False)
    return "Volvieron los dibujos incluidos."


def logo(request, datos):
    """Con archivo lo cambia; sin archivo, lo quita."""
    marca = _objeto(datos, "marca")
    if "archivo" in request.FILES:
        archivo = dibujos.validar_foto(request.FILES["archivo"])
    else:
        archivo = ""
        _recordar(request, [marca])
    marca.logo = archivo
    marca.save(update_fields=["logo"])
    return f"Logo de {marca} guardado." if archivo else f"{marca} quedó sin logo."


ACCIONES = {
    "agregar": agregar, "renombrar": renombrar, "borrar": borrar, "mover": mover, "pasar": pasar,
    "ubicar": ubicar, "sacar": sacar, "logo": logo, "deshacer": deshacer,
    "usar-dibujo": usar_dibujo, "agregar-dibujo": agregar_dibujo, "reponer-dibujos": reponer_dibujos,
}


@require_POST
def accion(request, cual):
    if cual not in ACCIONES:
        raise Http404
    request.deshacer = ""
    try:
        with transaction.atomic():
            aviso = ACCIONES[cual](request, request.POST)
    except ValidationError as e:
        return JsonResponse({"error": " ".join(e.messages), "estado": estado()}, status=400)
    except Http404:
        return JsonResponse({"error": "Eso cambió en otra ventana.", "estado": estado()}, status=404)
    request.session["deshacer"] = request.deshacer
    return JsonResponse({"aviso": aviso, "deshacer": bool(request.deshacer), "estado": estado()})
