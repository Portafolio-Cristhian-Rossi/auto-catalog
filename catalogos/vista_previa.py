"""Una página del catálogo con el diseño de ahora, para verla en la pantalla sin imprimir.

Usa la misma plantilla que el PDF con una muestra de los productos, para que sea rápido.
"""

from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.utils import timezone
from django.utils.html import escape

from inventario.models import GrupoVersiones, Producto, Sistema, TipoPieza

from . import generador
from .models import CARPETA_BICIS, CARPETA_BICIS_URL, CatalogoGenerado

PRODUCTOS_POR_SECCION = 6


def html(diseno, aperturas, pagina):
    """pagina: "productos", "portada", "indice" o "seccion-<id>". aperturas: {id de sistema: Imagen}."""
    catalogo = CatalogoGenerado(incluir_sin_stock=True, portada=diseno.portada)
    todos = generador.consulta_de_productos(catalogo)
    muestra = [
        p
        for s in Sistema.objects.all()
        for p in todos.filter(tipo_pieza__sistema=s)[:PRODUCTOS_POR_SECCION]
    ]
    imagenes = {pk: generador.imagen_de_pagina(i) for pk, i in aperturas.items()}
    paginas, secciones = generador.armar_paginas(catalogo, muestra, imagenes)

    if pagina == "indice":
        elegida = paginas[1]
    elif pagina.startswith("seccion-"):
        elegida = _apertura(paginas, int(pagina.removeprefix("seccion-")), imagenes)
    elif pagina == "productos":
        elegida = _pagina_de_productos(todos, secciones)
    else:
        elegida = paginas[0]

    contexto = generador.contexto(catalogo, diseno, paginas, secciones, muestra)
    contexto |= {"paginas": [elegida], "total_productos": todos.count()}
    if diseno.whatsapp:
        generador.poner_links(diseno, [elegida], catalogo.generado)
    return _para_el_navegador(render_to_string("catalogos/catalogo.html", contexto))


def de_catalogo(catalogo, pagina):
    """Una página de un catálogo por generar. pagina: el número, o "productos" para la primera con fichas."""
    diseno, paginas, secciones, productos = generador.preparar(catalogo)
    if pagina == "productos":
        elegida = next(p for p in paginas if p.tipo == "productos")
    else:
        elegida = paginas[max(1, min(pagina, len(paginas))) - 1]
    if diseno.whatsapp:
        generador.poner_links(diseno, [elegida], catalogo.generado)
    contexto = generador.contexto(catalogo, diseno, paginas, secciones, productos) | {"paginas": [elegida]}
    return {
        "html": _para_el_navegador(render_to_string("catalogos/catalogo.html", contexto)),
        "pagina": elegida.numero, "es": elegida.tipo,
        "paginas": len(paginas), "productos": len(productos),
    }


def _apertura(paginas, sistema_id, imagenes):
    for p in paginas:
        if p.tipo == "apertura" and p.seccion.sistema.pk == sistema_id:
            return p
    # Una parte sin productos no sale en el catálogo, pero su imagen se puede ir eligiendo.
    sistema = Sistema.objects.get(pk=sistema_id)
    return generador.Pagina("apertura", 3, generador.Seccion(1, sistema, imagen=imagenes.get(sistema_id, "")))


def _pagina_de_productos(todos, secciones):
    """Siempre con un producto nuevo, uno sin stock y uno con versiones, para ver cómo quedan."""
    sueltos = list(todos.filter(grupo=None).order_by("-en_stock", "tipo_pieza__sistema__orden", "pk")[:5])
    grupo = (
        todos.exclude(grupo=None).order_by("tipo_pieza__sistema__orden", "grupo_id")
        .values_list("grupo_id", flat=True).first()
    )
    versiones = list(todos.filter(grupo=grupo)) if grupo else []
    while len(sueltos) < 2:
        sueltos.append(_de_ejemplo(len(sueltos)))
    # Solo en memoria: no se guarda nada.
    hoy = timezone.localdate()
    sueltos[0].fecha_alta, sueltos[0].en_stock = hoy, True
    sueltos[1].fecha_alta, sueltos[1].en_stock = hoy - timedelta(days=3650), False
    fichas = [
        f
        for lista in (sueltos[:2], versiones, sueltos[2:])
        for f in (
            generador.armar_fichas(lista) if all(p.pk for p in lista)
            else [generador.Ficha([p]) if not p.pk else generador.armar_fichas([p])[0] for p in lista]
        )
    ]
    if not versiones:
        fichas.insert(2, _ficha_con_versiones_de_ejemplo())
    seccion = secciones[0] if secciones else None
    return generador.paginas_de_fichas(fichas, 4, seccion)[0]


def _tipo_de_ejemplo():
    return TipoPieza(pk=0, nombre="Tipo de pieza", sistema=Sistema(pk=0, nombre="Parte"))


def _de_ejemplo(numero, **datos):
    return Producto(
        codigo=f"EJ-{numero + 1}", nombre="Producto de ejemplo", tipo_pieza=_tipo_de_ejemplo(),
        vinetas="Una característica\nOtra característica", precio=10, **datos,
    )


def _ficha_con_versiones_de_ejemplo():
    grupo = GrupoVersiones(pk=0, nombre="Ejemplo con versiones", vinetas="Una característica")
    versiones = [_de_ejemplo(i, grupo=grupo, version=f"Versión {i - 1}", en_stock=i < 3) for i in (2, 3)]
    return generador.Ficha(versiones, grupo=grupo)


def _para_el_navegador(texto):
    """El PDF lee las imágenes del disco; el navegador las pide a la aplicación."""
    media = escape(Path(settings.MEDIA_ROOT).as_uri())
    return (
        texto.replace(media + "/", "/" + settings.MEDIA_URL.lstrip("/"))
        .replace(escape(CARPETA_BICIS.as_uri()) + "/", static(CARPETA_BICIS_URL))
    )
