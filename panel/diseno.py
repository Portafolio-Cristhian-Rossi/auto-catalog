"""Diseño: cómo se ve el catálogo. Se toca la página y se cambia lo que se tocó.

La página que se muestra es la misma plantilla del PDF (catalogos/vista_previa.py).
"""

import re

from django.conf import settings
from django.core import serializers
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from catalogos import dibujos, estilo, vista_previa
from catalogos.models import AperturaSeccion, CatalogoGenerado, DisenoCatalogo, Imagen, Letra
from inventario.models import Sistema

from .acciones import objeto, responder

ARCHIVOS = ["logo", "nuevo_imagen", "sin_stock_imagen"]
SI_O_NO = ["indice_con_bosquejo", "textos_sobre_imagenes"]
# Lo que repone "Volver al aspecto original".
ASPECTO = [
    "color_principal", "color_precio", "color_fondo", "color_whatsapp", "letra", "tamano_letra",
    "distribucion", "borde", "esquinas", "nuevo_texto", "nuevo_color", "nuevo_forma",
    "nuevo_esquina", "sin_stock_texto", "sin_stock_color", "sin_stock_forma", "sin_stock_esquina",
]
CAMBIABLES = ["nombre_negocio", "whatsapp", *SI_O_NO, *ASPECTO]
# Se prueba mucho hasta que gusta: se puede volver varios pasos atrás.
MAXIMO_PASOS = 30


@require_GET
def pantalla(request):
    return render(request, "panel/diseno.html", {"estado": estado(request)})


@require_GET
def hoja(request):
    pagina = request.GET.get("pagina", "")
    if pagina.startswith("seccion-"):
        objeto(Sistema, pagina.removeprefix("seccion-"))
    diseno = DisenoCatalogo.obtener()
    aperturas = {a.sistema_id: a.imagen for a in diseno.aperturas.select_related("imagen")}
    return HttpResponse(vista_previa.html(diseno, aperturas, pagina))


def estado(request):
    diseno = DisenoCatalogo.obtener()
    ruta_logo = diseno.ruta_logo
    return {
        "valores": {c: getattr(diseno, c) for c in CAMBIABLES} | {"portada": diseno.portada_id},
        "archivos": {c: getattr(diseno, c).url if getattr(diseno, c) else "" for c in ARCHIVOS},
        # El que está en la carpeta de datos, si no se subió ninguno.
        "logo_local": f"{settings.MEDIA_URL}identidad/{ruta_logo.name}" if ruta_logo and not diseno.logo else "",
        "aperturas": dict(diseno.aperturas.values_list("sistema_id", "imagen_id")),
        "imagenes": [{"id": i.pk, "nombre": i.nombre, "url": i.imagen.url} for i in Imagen.objects.all()],
        "secciones": list(Sistema.objects.values("id", "nombre")),
        "letras": [{"valor": v, "nombre": n, "css": estilo.LETRAS[v]} for v, n in Letra.choices],
        "dias_nuevo": settings.DIAS_PRODUCTO_NUEVO,
        "pasos": len(request.session.get("pasos_diseno", [])),
    }


@require_POST
def accion(request, cual):
    return responder(request, ACCIONES, cual, lambda: estado(request))


# --- Deshacer ---
def _foto(diseno):
    """Cómo está el diseño. El dibujo de la bici no va: se elige en Estructura."""
    return {
        "campos": {c: getattr(diseno, c) for c in CAMBIABLES}
        | {c: getattr(diseno, c).name or "" for c in ARCHIVOS}
        | {"portada_id": diseno.portada_id},
        "aperturas": list(diseno.aperturas.order_by("sistema").values_list("sistema_id", "imagen_id")),
    }


def _anotar(request, antes, imagenes=(), creada=None, catalogos=()):
    """Un paso para deshacer. imagenes: las que se van a borrar o cambiar, como están ahora."""
    paso = antes | {
        "imagenes": serializers.serialize("json", imagenes),
        "creada": creada and creada.pk,
        "catalogos": list(catalogos),
    }
    # Por la base: lo mismo que se va a leer de la sesión.
    paso["aperturas"] = [list(a) for a in paso["aperturas"]]
    request.session["pasos_diseno"] = [*request.session.get("pasos_diseno", []), paso][-MAXIMO_PASOS:]


def deshacer(request, datos):
    pasos = request.session.get("pasos_diseno", [])
    if not pasos:
        raise ValidationError("No hay nada más para deshacer.")
    paso = pasos[-1]
    diseno = DisenoCatalogo.obtener()
    for o in serializers.deserialize("json", paso["imagenes"]):
        o.save()
        CatalogoGenerado.objects.filter(pk__in=paso["catalogos"], portada=None).update(portada=o.object)
    Imagen.objects.filter(pk=paso["creada"]).delete()
    hay = set(Imagen.objects.values_list("pk", flat=True))
    for campo, valor in paso["campos"].items():
        setattr(diseno, campo, valor)
    if diseno.portada_id not in hay:
        diseno.portada = None
    diseno.save()
    diseno.aperturas.all().delete()
    partes = set(Sistema.objects.values_list("pk", flat=True))
    AperturaSeccion.objects.bulk_create(
        AperturaSeccion(diseno=diseno, sistema_id=s, imagen_id=i)
        for s, i in paso["aperturas"] if s in partes and i in hay
    )
    request.session["pasos_diseno"] = pasos[:-1]
    return ""


# --- Acciones ---
def cambiar(request, datos):
    """Uno o varios campos juntos (una combinación de colores cambia tres)."""
    campos = [c for c in datos if c != "csrfmiddlewaretoken"]
    if not campos or set(campos) - set(CAMBIABLES):
        raise Http404
    diseno = DisenoCatalogo.obtener()
    antes = _foto(diseno)
    for c in campos:
        setattr(diseno, c, datos[c] == "1" if c in SI_O_NO else datos[c].strip())
    diseno.clean_fields(exclude=[f.name for f in diseno._meta.fields if f.name not in campos])
    if "whatsapp" in campos:
        diseno.clean()
    if _foto(diseno) != antes:
        diseno.save()
        _anotar(request, antes)
    return ""


def archivo(request, datos):
    """El logo o la imagen propia de un sello. Sin archivo, se quita."""
    campo = datos.get("campo")
    if campo not in ARCHIVOS:
        raise Http404
    subido = request.FILES.get("archivo")
    if subido and campo == "logo" and subido.name.lower().endswith(".svg"):
        if b"<svg" not in subido.read():
            raise ValidationError("Ese archivo no es una imagen.")
        subido.seek(0)
    elif subido:
        if campo == "logo":
            FileExtensionValidator(
                [*dibujos.FOTOS, "svg"], "Ese archivo no sirve: tiene que ser PNG, JPG, WEBP o SVG."
            )(subido)
        subido = dibujos.validar_foto(subido)
    diseno = DisenoCatalogo.obtener()
    antes = _foto(diseno)
    setattr(diseno, campo, subido or "")
    diseno.save()
    if _foto(diseno) != antes:
        _anotar(request, antes)
    return ""


def _poner_imagen(diseno, donde, imagen):
    if donde == "portada":
        diseno.portada = imagen
        diseno.save()
        return
    sistema = objeto(Sistema, donde)
    if imagen:
        AperturaSeccion.objects.update_or_create(sistema=sistema, defaults={"diseno": diseno, "imagen": imagen})
    else:
        AperturaSeccion.objects.filter(sistema=sistema).delete()


def imagen(request, datos):
    """La de la portada o la de una sección; vacía, la página se arma con fotos de productos."""
    elegida = objeto(Imagen, datos["imagen"]) if datos.get("imagen") else None
    diseno = DisenoCatalogo.obtener()
    antes = _foto(diseno)
    _poner_imagen(diseno, datos.get("donde", ""), elegida)
    if _foto(diseno) != antes:
        _anotar(request, antes)
    return ""


def subir_imagen(request, datos):
    subida = dibujos.validar_foto(request.FILES.get("archivo"))
    nombre = re.sub(r"\.[^.]+$", "", subida.name)[:80].strip() or "Imagen"
    diseno = DisenoCatalogo.obtener()
    antes = _foto(diseno)
    nueva = Imagen.objects.create(nombre=nombre, imagen=subida)
    _poner_imagen(diseno, datos.get("donde", ""), nueva)
    _anotar(request, antes, creada=nueva)
    return ""


def nombre_imagen(request, datos):
    i = objeto(Imagen, datos.get("imagen"))
    nombre = datos.get("nombre", "").strip()
    if not nombre:
        raise ValidationError("Escribí un nombre.")
    if nombre != i.nombre:
        _anotar(request, _foto(DisenoCatalogo.obtener()), imagenes=[i])
        i.nombre = nombre[:80]
        i.save()
    return ""


def borrar_imagen(request, datos):
    i = objeto(Imagen, datos.get("imagen"))
    _anotar(
        request, _foto(DisenoCatalogo.obtener()), imagenes=[i],
        catalogos=CatalogoGenerado.objects.filter(portada=i).values_list("pk", flat=True),
    )
    i.delete()
    return f"Se borró {i.nombre}. Con “Deshacer” vuelve."


def original(request, datos):
    diseno = DisenoCatalogo.obtener()
    antes = _foto(diseno)
    for c in ASPECTO:
        setattr(diseno, c, diseno._meta.get_field(c).default)
    diseno.nuevo_imagen = diseno.sin_stock_imagen = ""
    if _foto(diseno) != antes:
        diseno.save()
        _anotar(request, antes)
    return "Volvió el aspecto original. Tu nombre, logo, WhatsApp e imágenes siguen igual."


ACCIONES = {
    "cambiar": cambiar, "archivo": archivo, "imagen": imagen, "subir-imagen": subir_imagen,
    "nombre-imagen": nombre_imagen, "borrar-imagen": borrar_imagen, "original": original,
    "deshacer": deshacer,
}
