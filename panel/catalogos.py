"""Catálogos: los que ya se generaron y la pantalla para armar uno nuevo."""

import json
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from catalogos import alertas, disenos, estilo, generador, vista_previa
from catalogos.models import AperturaSeccion, CatalogoGenerado, DisenoCatalogo, Imagen, Letra
from inventario.models import Marca, Sistema

from . import acciones, diseno as pantalla_diseno
from .acciones import objeto, recordar, responder

ANCHO_TAPA, ANCHO_PAGINA = 460, 1200
PRECIOS = ("con", "sin", "ajuste")


@require_GET
def pantalla(request):
    return render(request, "panel/catalogos.html", {"estado": estado()})


def estado():
    diseno = DisenoCatalogo.obtener()
    lista = CatalogoGenerado.objects.annotate(cantidad=Count("items")).order_by("-generado", "-pk")
    return {
        "catalogos": [_resumen(c) for c in lista],
        "actual": {"campos": disenos.foto(diseno)["campos"], "portada": diseno.portada_id},
        "imagenes": [{"id": i.pk, "nombre": i.nombre, "url": i.imagen.url} for i in Imagen.objects.all()],
        "partes": list(Sistema.objects.values("id", "nombre")),
        "marcas": [{"id": m.pk, "nombre": m.nombre, "logo": m.logo.url if m.logo else ""} for m in Marca.objects.all()],
        "letras": [{"valor": v, "nombre": n, "css": estilo.LETRAS[v]} for v, n in Letra.choices],
        "dias_nuevo": settings.DIAS_PRODUCTO_NUEVO,
        "hoy": timezone.localdate().isoformat(),
    }


def _resumen(c):
    situacion = alertas.estado(c)
    return {
        "id": c.pk,
        "nombre": str(c),
        "titulo": c.titulo,
        "fecha": timezone.localtime(c.generado).strftime("%Y-%m-%dT%H:%M"),
        "version": int(c.generado.timestamp()),  # para que el navegador no muestre una tapa vieja
        "tipo": c.tipo,
        "sin_stock": c.incluir_sin_stock,
        "portada": c.portada_id,
        "opciones": c.con_opciones,
        "diseno": c.diseno and c.diseno["campos"],
        "productos": c.cantidad,
        "paginas": c.paginas,
        "pdf": c.archivo.url if c.archivo and Path(c.archivo.path).exists() else "",
        "viejo": situacion.resumen,
        "grave": bool(situacion.graves),
    }


@require_GET
def detalle(request, pk):
    """Lo que lleva un catálogo y qué cambió desde que se hizo."""
    c = get_object_or_404(CatalogoGenerado, pk=pk)
    situacion = alertas.estado(c)
    return JsonResponse({
        "productos": [
            {"codigo": i.codigo, "nombre": i.nombre, "pagina": i.pagina} for i in c.items.all()
        ],
        "cambios": [
            {"codigo": x.item.codigo, "nombre": x.item.nombre, "motivo": x.motivo, "grave": x.grave}
            for x in situacion.cambios
        ] + [
            {"codigo": p.codigo, "nombre": p.nombre, "motivo": "hoy entraría y no está", "grave": False}
            for p in situacion.faltan
        ],
    })


@require_GET
def pagina(request, pk, numero):
    """Una página del PDF como imagen; la 0 es la tapa chica de la lista."""
    c = get_object_or_404(CatalogoGenerado, pk=pk)
    datos = _tapa(c) if numero == 0 else generador.imagen_de_pdf(c, numero, ANCHO_PAGINA)
    if datos is None:
        raise Http404
    return HttpResponse(datos, content_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


def _tapa(c):
    if not c.archivo or not Path(c.archivo.path).exists():
        return None
    carpeta = Path(settings.MEDIA_ROOT) / generador.CARPETA_FOTOS_PDF
    destino = carpeta / f"tapa_{c.pk}_{int(Path(c.archivo.path).stat().st_mtime)}.jpg"
    if not destino.exists():
        datos = generador.imagen_de_pdf(c, 1, ANCHO_TAPA)
        if datos is None:
            return None
        carpeta.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(datos)
    return destino.read_bytes()


# --- El catálogo que se está armando ---
def _entero(valor, minimo, maximo):
    if type(valor) is not int or not minimo <= valor <= maximo:
        raise ValidationError("Revisá las opciones del catálogo.")
    return valor


def _ids(valores):
    if not isinstance(valores, list):
        raise ValidationError("Revisá las opciones del catálogo.")
    return [_entero(v, 1, 10**15) for v in valores]


def armar(request):
    """El catálogo (sin guardar) que describe el pedido. Devuelve también los datos recibidos."""
    try:
        datos = json.loads(request.POST.get("datos", ""))
        elegidas, retoques = dict(datos["opciones"]), dict(datos["retoques"])
        tipo, titulo, base = datos["tipo"], str(datos["titulo"]).strip(), datos["base"]
    except (ValueError, KeyError, TypeError):
        raise ValidationError("Revisá las opciones del catálogo.")
    if tipo not in CatalogoGenerado.Tipo.values or elegidas.get("precios") not in PRECIOS:
        raise ValidationError("Revisá las opciones del catálogo.")
    opciones = {
        "dias": _entero(elegidas.get("dias"), 1, 3650),
        "partes": _ids(elegidas.get("partes")),
        "marca": elegidas.get("marca") and _entero(elegidas["marca"], 1, 10**15),
        "sacados": _ids(elegidas.get("sacados")),
        "precios": elegidas["precios"],
        "ajuste": _entero(elegidas.get("ajuste"), -90, 300),
        **{c: bool(elegidas.get(c)) for c in ("portada", "indice", "aperturas")},
    }
    return CatalogoGenerado(
        tipo=tipo,
        titulo=titulo[:120],
        incluir_sin_stock=bool(datos.get("sin_stock")),
        portada=objeto(Imagen, str(datos["portada"])) if datos.get("portada") else None,
        opciones=opciones,
        diseno=_diseno(base, retoques),
    ), datos


def _diseno(base, retoques):
    """El de un catálogo anterior o el de ahora (base vacía), con los retoques encima."""
    guardado = objeto(CatalogoGenerado, str(base)).diseno if base else None
    guardado = guardado or disenos.foto(DisenoCatalogo.obtener())
    if set(retoques) - set(disenos.ASPECTO):
        raise ValidationError("Revisá las opciones del catálogo.")
    if retoques:
        prueba = DisenoCatalogo(**retoques)
        prueba.clean_fields(exclude=[f.name for f in prueba._meta.fields if f.name not in retoques])
    return guardado | {"campos": guardado["campos"] | retoques}


@require_POST
def vista(request):
    """Una página del catálogo que se está armando, cuánto ocuparía y qué fichas tiene."""
    try:
        catalogo, datos = armar(request)
    except ValidationError as e:
        return JsonResponse({"error": " ".join(e.messages)}, status=400)
    numero = datos.get("pagina")
    respuesta = {
        "titulo": catalogo.titulo_por_defecto(),
        "fichas": _fichas(catalogo),
        "html": "", "pagina": 1, "es": "", "paginas": 0, "productos": 0,
    }
    try:
        respuesta |= vista_previa.de_catalogo(catalogo, numero if type(numero) is int else "productos")
    except generador.ErrorDeGeneracion:
        pass  # no queda ningún producto: la pantalla lo dice
    return JsonResponse(respuesta)


def _fichas(catalogo):
    """Lo que se puede sacar: un producto, o un grupo entero con sus versiones."""
    fichas = {}
    for p in generador.consulta_de_productos(catalogo, con_sacados=True).prefetch_related(None):
        clave = f"g{p.grupo_id}" if p.grupo_id else p.pk
        ficha = fichas.setdefault(clave, {
            "nombre": p.grupo.nombre if p.grupo else p.nombre, "codigo": p.codigo, "ids": [],
        })
        ficha["ids"].append(p.pk)
    return list(fichas.values())


# --- Acciones ---
@require_POST
def accion(request, cual):
    if cual in GENERAN:
        return _generar(request, GENERAN[cual])
    return responder(request, ACCIONES, cual, estado)


def _generar(request, crear):
    """Aparte de las demás: tarda, y no conviene tener la base tomada mientras imprime."""
    try:
        catalogo = crear(request)
        generador.generar(catalogo)
    except ValidationError as e:
        return JsonResponse({"error": " ".join(e.messages), "estado": estado()}, status=400)
    except generador.ErrorDeGeneracion as e:
        return JsonResponse({"error": f"No se pudo generar el catálogo. {e}", "estado": estado()}, status=400)
    except Http404:
        return JsonResponse({"error": "Eso cambió en otra ventana.", "estado": estado()}, status=404)
    request.session["deshacer"] = None
    return JsonResponse({"aviso": "", "deshacer": False, "ficha": catalogo.pk, "estado": estado()})


def _igual(request):
    """Las mismas opciones y el mismo diseño, con los productos de hoy."""
    c = objeto(CatalogoGenerado, request.POST.get("catalogo"))
    return CatalogoGenerado(
        tipo=c.tipo, titulo=c.titulo, incluir_sin_stock=c.incluir_sin_stock, portada=c.portada,
        opciones=c.opciones, diseno=c.diseno,
    )


GENERAN = {"generar": lambda request: armar(request)[0], "igual": _igual}


def borrar(request, datos):
    # El PDF queda en la carpeta: así se puede deshacer.
    c = objeto(CatalogoGenerado, datos.get("catalogo"))
    recordar(request, [c, *c.items.all()])
    c.delete()
    return f"Se borró “{c}”."


def adoptar(request, datos):
    """El diseño de ese catálogo pasa a ser el de ahora. Es un paso más de los de Diseño."""
    c = objeto(CatalogoGenerado, datos.get("catalogo"))
    if not c.diseno:
        raise ValidationError("Ese catálogo no guardó su diseño.")
    antes = pantalla_diseno.foto(DisenoCatalogo.obtener())
    nuevo, aperturas = disenos.aplicar(c.diseno)
    nuevo.portada = c.portada
    nuevo.save()
    nuevo.aperturas.all().delete()
    partes = set(Sistema.objects.values_list("pk", flat=True))
    AperturaSeccion.objects.bulk_create(
        AperturaSeccion(diseno=nuevo, sistema_id=s, imagen=i) for s, i in aperturas.items() if s in partes
    )
    if pantalla_diseno.foto(nuevo) == antes:
        return "Ya es tu diseño de ahora."
    pantalla_diseno.anotar(request, antes)
    request.deshacer = {"diseno": True}
    return "Listo: ahora tu diseño es este."


def deshacer(request, datos):
    if (request.session.get("deshacer") or {}).get("diseno"):
        pantalla_diseno.deshacer(request, datos)
        return "Volvió tu diseño de antes."
    return acciones.deshacer(request, datos)


ACCIONES = {"borrar": borrar, "adoptar": adoptar, "deshacer": deshacer}
