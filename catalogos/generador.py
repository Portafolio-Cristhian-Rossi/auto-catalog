"""Arma el catálogo PDF: elige los productos, los reparte en páginas y lo imprime.

La maquetación es fija (6 fichas por página) y las páginas se arman acá, no en el
navegador: así el índice sabe en qué página empieza cada sección sin tener que medir
nada. El HTML se imprime con Microsoft Edge, que viene con Windows; si no está, con el
Chromium de Playwright.
"""

import logging
import tempfile
import threading
from dataclasses import dataclass, field
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import pymupdf
from django.conf import settings
from django.core.files import File
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.text import slugify
from PIL import Image, ImageChops, ImageOps

from inventario.models import Producto, TamanoFicha
from respaldos import respaldo

from . import bosquejo, disenos, estilo, whatsapp
from .models import CatalogoGenerado, DisenoCatalogo, ItemCatalogo

logger = logging.getLogger(__name__)

# Cada página tiene 3 filas de 2 módulos; una ficha ancha ocupa la fila entera.
FILAS_POR_PAGINA = 3
# Fotos que se muestran como máximo en una ficha (la ancha las pone todas en fila).
MAXIMO_FOTOS_FICHA = 4
# En "automático", desde cuántas fotos o versiones la ficha pasa a ser ancha.
FOTOS_PARA_ANCHA = 3
VERSIONES_PARA_ANCHA = 4
# Las fotos originales pesan mucho: para el PDF se usa una copia en JPEG de este lado.
LADO_FOTO_PDF = 700
CARPETA_FOTOS_PDF = "cache_pdf"
# Subirlo cuando cambie cómo se preparan las fotos, para no reusar copias viejas.
VERSION_FOTOS_PDF = 2
# Imágenes de página completa (portada, aperturas): A4 a unos 200 ppp.
LADO_IMAGEN_PAGINA = 2400
# PyMuPDF no admite dos hilos a la vez, y la lista pide varias tapas juntas.
CERROJO_PDF = threading.Lock()


class ErrorDeGeneracion(Exception):
    pass


@dataclass
class Ficha:
    """Lo que ocupa un lugar en la página: un producto suelto o un grupo con sus versiones."""

    productos: list  # el producto, o las versiones del grupo que entran en este catálogo
    fotos: list = field(default_factory=list)  # URIs file://
    logo_marca: str = ""  # URI file:// del logo de la marca, o "" si no tiene
    grupo: object = None  # GrupoVersiones, si es una ficha con versiones
    ancha: bool = False

    @property
    def producto(self):
        return self.productos[0]

    @property
    def foto(self):
        return self.fotos[0] if self.fotos else ""

    @property
    def nombre(self):
        return self.grupo.nombre if self.grupo else self.producto.nombre

    @property
    def vinetas(self):
        if self.grupo:
            return self.grupo.lista_vinetas
        return self.producto.lista_vinetas

    @property
    def rotulo_tipo(self):
        """El tipo de pieza; si las versiones son de tipos distintos, el sistema."""
        tipos = {p.tipo_pieza for p in self.productos}
        return self.producto.tipo_pieza.nombre if len(tipos) == 1 else self.producto.tipo_pieza.sistema.nombre

    @property
    def es_nuevo(self):
        return any(p.es_nuevo for p in self.productos)

    @property
    def sin_stock(self):
        return not any(p.en_stock for p in self.productos)


@dataclass
class Seccion:
    numero: int
    sistema: object
    pagina: int = 0
    fichas: list = field(default_factory=list)
    imagen: str = ""  # URI de la imagen de apertura elegida, o "" para usar fotos

    @property
    def tipos(self):
        """Tipos de pieza de la sección, sin repetir y en orden."""
        vistos = []
        for f in self.fichas:
            if f.producto.tipo_pieza not in vistos:
                vistos.append(f.producto.tipo_pieza)
        return vistos

    @property
    def fotos_portada(self):
        return [f.foto for f in self.fichas if f.foto][:4]


@dataclass
class Pagina:
    tipo: str  # "portada", "indice", "apertura" o "productos"
    numero: int
    seccion: Seccion | None = None
    fichas: list = field(default_factory=list)

    @property
    def empieza_seccion(self):
        return self.seccion is not None and self.seccion.pagina == self.numero


def productos_para(catalogo):
    return list(consulta_de_productos(catalogo))


def consulta_de_productos(catalogo, con_sacados=False):
    """con_sacados: también los que se sacaron a mano, para poder volver a ponerlos."""
    opciones = catalogo.con_opciones
    productos = (
        Producto.objects.activos()
        .select_related("tipo_pieza__sistema", "marca")
        .select_related("grupo")
        .prefetch_related("fotos", "grupo__fotos")
        .order_by("tipo_pieza__sistema__orden", "tipo_pieza__orden", "nombre")
    )
    if catalogo.tipo == CatalogoGenerado.Tipo.NOVEDADES:
        productos = productos.filter(fecha_alta__gte=timezone.localdate() - timedelta(days=opciones["dias"]))
    elif catalogo.tipo == CatalogoGenerado.Tipo.SELECCION:
        productos = productos.filter(tipo_pieza__sistema__in=opciones["partes"])
        if opciones["marca"]:
            productos = productos.filter(marca=opciones["marca"])
    if not catalogo.incluir_sin_stock:
        productos = productos.filter(en_stock=True)
    if opciones["sacados"] and not con_sacados:
        productos = productos.exclude(pk__in=opciones["sacados"])
    return productos


def fotos_de(objeto, prefijo):
    """Las fotos (hasta MAXIMO_FOTOS_FICHA) de un producto o de un grupo, listas para el PDF."""
    fotos = list(objeto.fotos.all())[:MAXIMO_FOTOS_FICHA]  # usa el prefetch
    return [u for u in (foto_para_pdf(f, f"{prefijo}{f.pk}") for f in fotos) if u]


def foto_para_pdf(foto, clave):
    """Copia liviana de una foto (JPEG sobre fondo blanco), con caché.

    clave distingue fotos de productos y de grupos, que tienen ids independientes.
    """
    origen = Path(foto.imagen.path)
    if not origen.exists():
        return ""
    carpeta = Path(settings.MEDIA_ROOT) / CARPETA_FOTOS_PDF
    carpeta.mkdir(parents=True, exist_ok=True)
    # El nombre incluye la fecha de modificación: si cambian la foto, se regenera.
    destino = carpeta / f"{clave}_{int(origen.stat().st_mtime)}_v{VERSION_FOTOS_PDF}.jpg"
    if not destino.exists():
        with Image.open(origen) as im:
            im = im.convert("RGBA")
            fondo = Image.new("RGB", im.size, "white")
            fondo.paste(im, mask=im.getchannel("A"))
            fondo = recortar_margen(fondo)
            fondo.thumbnail((LADO_FOTO_PDF, LADO_FOTO_PDF))
            fondo.save(destino, "JPEG", quality=85)
    return destino.as_uri()


def logo_de(marca):
    if marca is None or not marca.logo:
        return ""
    origen = Path(marca.logo.path)
    return logo_recortado(origen, f"marca{marca.pk}") if origen.exists() else ""


def logo_principal(diseno):
    """El logo del negocio: el subido, o el logotipo local, o "" (se escribe el nombre)."""
    origen = diseno.ruta_logo
    return logo_recortado(origen, "principal") if origen else ""


def logo_recortado(origen, clave):
    """Copia del logo sin el margen vacío, con caché.

    Los logos que se suben suelen venir con mucho aire alrededor (por ejemplo, un
    cuadrado de 1024 px con el logo en una franja finita) y en la ficha quedarían
    diminutos. Se conserva la transparencia. Un SVG se usa tal cual.
    """
    if origen.suffix.lower() == ".svg":
        return origen.as_uri()
    carpeta = Path(settings.MEDIA_ROOT) / CARPETA_FOTOS_PDF
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f"logo_{clave}_{int(origen.stat().st_mtime)}_v{VERSION_FOTOS_PDF}.png"
    if not destino.exists():
        with Image.open(origen) as im:
            im = im.convert("RGBA")
            transparente = im.getchannel("A").getextrema()[0] < 255
            caja = im.getchannel("A").getbbox() if transparente else caja_sin_blanco(im)
            if caja:
                im = im.crop(caja)
            im.save(destino)
    return destino.as_uri()


def imagen_de_pagina(imagen):
    """Copia en JPEG, del tamaño justo para una página A4, de una imagen de la biblioteca."""
    return foto_de_pagina(Path(imagen.imagen.path), f"pagina_{imagen.pk}") if imagen else ""


def foto_de_pagina(origen, clave):
    if not origen.exists():
        return ""
    carpeta = Path(settings.MEDIA_ROOT) / CARPETA_FOTOS_PDF
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f"{clave}_{int(origen.stat().st_mtime)}_v{VERSION_FOTOS_PDF}.jpg"
    if not destino.exists():
        with Image.open(origen) as im:
            im = ImageOps.exif_transpose(im).convert("RGBA")  # las del celular vienen giradas
            fondo = Image.new("RGB", im.size, "white")
            fondo.paste(im, mask=im.getchannel("A"))
            fondo.thumbnail((LADO_IMAGEN_PAGINA, LADO_IMAGEN_PAGINA))
            fondo.save(destino, "JPEG", quality=88)
    return destino.as_uri()


def caja_sin_blanco(imagen):
    """Rectángulo con contenido; lo casi blanco (ruido de compresión) cuenta como margen."""
    blanco = Image.new("RGB", imagen.size, "white")
    diferencia = ImageChops.difference(imagen.convert("RGB"), blanco).convert("L")
    return diferencia.point(lambda v: 255 if v > 12 else 0).getbbox()


def marcas_con_logo(paginas):
    """Las marcas del catálogo que tienen logo, sin repetir, para la portada."""
    vistas = {}
    for pagina in paginas:
        for ficha in pagina.fichas:
            if ficha.logo_marca:
                vistas.setdefault(ficha.producto.marca.nombre, ficha.logo_marca)
    return sorted(vistas.items())


def recortar_margen(imagen):
    """Saca el margen blanco alrededor del producto, para que la foto llene la ficha."""
    caja = caja_sin_blanco(imagen)
    if not caja:
        return imagen
    borde = max(imagen.size) // 50  # un poco de aire alrededor
    x0, y0, x1, y1 = caja
    return imagen.crop(
        (max(x0 - borde, 0), max(y0 - borde, 0),
         min(x1 + borde, imagen.width), min(y1 + borde, imagen.height))
    )


def armar_fichas(productos):
    """Un producto suelto es una ficha; las versiones de un grupo comparten una sola.

    La ficha del grupo va donde caería su primera versión. Las versiones que no entran
    en el catálogo (por ejemplo, sin stock) ya vienen filtradas: su fila no aparece.
    """
    fichas, por_grupo = [], {}
    for p in productos:
        if p.grupo_id in por_grupo:
            por_grupo[p.grupo_id].productos.append(p)
            continue
        ficha = Ficha([p], grupo=p.grupo)
        if p.grupo_id:
            por_grupo[p.grupo_id] = ficha
        fichas.append(ficha)

    for f in fichas:
        if f.grupo:
            # Fotos del grupo; si no tiene, las de la primera versión que tenga.
            f.fotos = fotos_de(f.grupo, "g") or next(
                (fs for fs in (fotos_de(v, "p") for v in f.productos) if fs), []
            )
            tamano = f.grupo.tamano_ficha
        else:
            f.fotos = fotos_de(f.producto, "p")
            tamano = f.producto.tamano_ficha
        f.logo_marca = logo_de(f.producto.marca)
        f.ancha = tamano == TamanoFicha.ANCHA or (
            tamano == TamanoFicha.AUTOMATICO
            and (len(f.fotos) >= FOTOS_PARA_ANCHA or len(f.productos) >= VERSIONES_PARA_ANCHA)
        )
    return fichas


def acomodar_en_filas(fichas):
    """Filas de dos fichas normales o de una ancha, respetando el orden lo más posible.

    Si llega una ancha cuando hay una normal sola esperando compañera, la ancha espera a
    que se complete esa fila: así no quedan huecos en el medio de la página.
    """
    filas, sola, anchas_en_espera = [], None, []
    for f in fichas:
        if f.ancha:
            if sola is None:
                filas.append([f])
            else:
                anchas_en_espera.append(f)
        elif sola is None:
            sola = f
        else:
            filas.append([sola, f])
            sola = None
            filas += [[a] for a in anchas_en_espera]
            anchas_en_espera = []
    if sola is not None:
        filas.append([sola])
    filas += [[a] for a in anchas_en_espera]
    return filas


def armar_paginas(catalogo, productos, aperturas=None):
    """Reparte los productos en páginas. aperturas: {id de sistema: URI de su imagen}."""
    aperturas = aperturas or {}
    opciones = catalogo.con_opciones
    fichas = armar_fichas(productos)

    paginas = []
    if opciones["portada"]:
        paginas.append(Pagina("portada", 1))
    if opciones["indice"]:
        paginas.append(Pagina("indice", len(paginas) + 1))
    if catalogo.tipo == CatalogoGenerado.Tipo.NOVEDADES and not opciones["indice"] and not opciones["aperturas"]:
        return paginas + paginas_de_fichas(fichas, len(paginas) + 1, None), []

    secciones = []
    por_sistema = groupby(fichas, key=lambda f: f.producto.tipo_pieza.sistema)
    for numero, (sistema, grupo) in enumerate(por_sistema, 1):
        seccion = Seccion(numero, sistema, fichas=list(grupo), imagen=aperturas.get(sistema.pk, ""))
        seccion.pagina = len(paginas) + 1
        secciones.append(seccion)
        if opciones["aperturas"]:
            paginas.append(Pagina("apertura", seccion.pagina, seccion))
        paginas += paginas_de_fichas(seccion.fichas, len(paginas) + 1, seccion)
    return paginas, secciones


def paginas_de_fichas(fichas, primera, seccion):
    filas = acomodar_en_filas(fichas)
    return [
        Pagina(
            "productos",
            primera + i,
            seccion,
            [f for fila in filas[desde : desde + FILAS_POR_PAGINA] for f in fila],
        )
        for i, desde in enumerate(range(0, len(filas), FILAS_POR_PAGINA))
    ]


def links_a_paginas(ruta):
    """Reescribe los links internos para que apunten directo a la página.

    Chrome/Edge los imprime como "destinos con nombre" (el link dice "ir a seccion-3" y
    el lector busca ese nombre en una tabla aparte). Los lectores de la compu los
    entienden, pero muchos del celular (el visor de Android, Google Drive, la vista
    previa de WhatsApp) no: el link no hace nada. Un destino explícito ("ir a la
    página 3, arriba de todo") lo entiende cualquier lector.
    Devuelve cuántos links reescribió.
    """
    ruta = Path(ruta)
    cambiados = 0
    with CERROJO_PDF, pymupdf.open(ruta) as doc:
        for pagina in doc:
            for link in pagina.get_links():
                if link["kind"] != pymupdf.LINK_NAMED or link.get("page", -1) < 0:
                    continue
                pagina.delete_link(link)
                pagina.insert_link({
                    "kind": pymupdf.LINK_GOTO,
                    "from": link["from"],
                    "page": link["page"],
                    "to": pymupdf.Point(0, 0),  # arriba de todo de la página destino
                    "zoom": 0,  # 0 = sin cambiar el zoom que tenga el lector
                })
                cambiados += 1
        if cambiados:
            temporal = ruta.with_suffix(".links.pdf")
            doc.save(temporal, garbage=3, deflate=True)
    if cambiados:
        temporal.replace(ruta)
    return cambiados


def imprimir_pdf(html, destino):
    from playwright.sync_api import Error as ErrorPlaywright
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory() as tmp:
        archivo_html = Path(tmp) / "catalogo.html"
        archivo_html.write_text(html, encoding="utf-8")
        with sync_playwright() as p:
            navegador = abrir_navegador(p, ErrorPlaywright)
            try:
                pagina = navegador.new_page()
                pagina.goto(archivo_html.as_uri(), wait_until="load")
                pagina.pdf(path=str(destino), prefer_css_page_size=True, print_background=True)
            finally:
                navegador.close()


def abrir_navegador(p, ErrorPlaywright):
    """Edge (viene con Windows), Chrome o, en desarrollo, el Chromium de Playwright."""
    error = None
    for canal in ("msedge", "chrome", None):
        try:
            return p.chromium.launch(channel=canal)
        except ErrorPlaywright as e:
            error = e
            logger.info("No se pudo abrir %s: %s", canal or "chromium", e)
    raise ErrorDeGeneracion(
        "No se encontró un navegador para imprimir el PDF. Instalá Microsoft Edge o Google Chrome."
    ) from error


def poner_links(diseno, paginas, generado):
    """El link "Pedir" de cada producto que sale en esas páginas."""
    fecha = timezone.localtime(generado)
    for pagina in paginas:
        for ficha in pagina.fichas:
            for producto in ficha.productos:
                producto.link_pedido = whatsapp.link_pedido(diseno.whatsapp, producto, fecha)


def contexto(catalogo, diseno, paginas, secciones, productos):
    """Lo que necesita catalogo.html, para el PDF y para la vista previa."""
    ahora = timezone.localtime(catalogo.generado)
    opciones = catalogo.con_opciones
    con_indice = bool(secciones) and opciones["indice"]
    return {
        "catalogo": catalogo,
        "titulo": str(catalogo),
        "paginas": paginas,
        "secciones": secciones,
        "total_productos": len(productos),
        "fecha": ahora,
        "con_indice": con_indice,
        "con_precios": opciones["precios"] != "sin",
        "fotos_portada": portada(secciones, paginas),
        "marcas": marcas_con_logo(paginas),
        "logo": logo_principal(diseno),
        "negocio": diseno.nombre_negocio,
        "link_whatsapp": whatsapp.link_general(diseno.whatsapp, ahora) if diseno.whatsapp else "",
        "imagen_portada": imagen_de_pagina(catalogo.portada),
        "estilo": estilo.para_plantilla(diseno),
        "textos_sobre_imagenes": diseno.textos_sobre_imagenes,
        "bosquejo": bosquejo.para_pdf(diseno, secciones, foto_de_pagina) if con_indice else None,
    }


def preparar(catalogo):
    """(diseño, páginas, secciones, productos) de un catálogo nuevo. Sin diseño elegido, el de ahora."""
    productos = productos_para(catalogo)
    if not productos:
        raise ErrorDeGeneracion("No hay productos para este catálogo.")
    for p in productos:  # solo en memoria: en el inventario el precio no cambia
        p.precio = catalogo.precio_publicado(p.precio)
    if catalogo.diseno is None:
        catalogo.diseno = disenos.foto(DisenoCatalogo.obtener())
    diseno, aperturas = disenos.aplicar(catalogo.diseno)
    imagenes = {sistema: imagen_de_pagina(i) for sistema, i in aperturas.items()}
    paginas, secciones = armar_paginas(catalogo, productos, imagenes)
    return diseno, paginas, secciones, productos


def generar(catalogo):
    """Genera el PDF de un catálogo nuevo (todavía sin guardar) y lo registra."""
    diseno, paginas, secciones, productos = preparar(catalogo)
    try:
        respaldo.hacer_backup("antes-de-generar")
    except respaldo.ErrorDeRespaldo:
        # Generar no pisa datos: si el disco de backups no está, igual se genera.
        logger.warning("Se generó el catálogo sin backup previo", exc_info=True)

    ahora = timezone.localtime(catalogo.generado)
    if diseno.whatsapp:
        poner_links(diseno, paginas, catalogo.generado)
    html = render_to_string(
        "catalogos/catalogo.html", contexto(catalogo, diseno, paginas, secciones, productos)
    )

    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "catalogo.pdf"
        imprimir_pdf(html, pdf)
        links_a_paginas(pdf)
        with CERROJO_PDF, pymupdf.open(pdf) as doc:
            impresas = doc.page_count
        if impresas != len(paginas):
            # Una ficha desbordó y el navegador agregó páginas: el índice quedaría mal.
            raise ErrorDeGeneracion(
                f"El PDF salió con {impresas} páginas en lugar de {len(paginas)}."
            )
        nombre = f"{slugify(str(catalogo))}_{ahora:%Y%m%d-%H%M}.pdf"
        with transaction.atomic():
            catalogo.paginas = impresas
            with open(pdf, "rb") as f:
                catalogo.archivo.save(nombre, File(f), save=False)
            catalogo.save()
            ItemCatalogo.objects.bulk_create(
                ItemCatalogo(
                    catalogo=catalogo,
                    producto=producto,
                    codigo=producto.codigo,
                    nombre=producto.nombre,
                    precio=producto.precio,
                    en_stock=producto.en_stock,
                    pagina=pagina.numero,
                )
                for pagina in paginas
                for ficha in pagina.fichas
                for producto in ficha.productos
            )
    return catalogo


def portada(secciones, paginas):
    """Hasta 6 fotos para la portada: una por sección, o las primeras que haya."""
    if secciones:
        fotos = [s.fotos_portada[0] for s in secciones if s.fotos_portada]
    else:
        fotos = [f.foto for p in paginas for f in p.fichas if f.foto]
    return fotos[:6]


def imagen_de_pdf(catalogo, numero, ancho):
    """Una página del PDF como JPEG, o None si no está."""
    if not catalogo.archivo or not Path(catalogo.archivo.path).exists():
        return None
    with CERROJO_PDF, pymupdf.open(catalogo.archivo.path) as doc:
        if not 1 <= numero <= doc.page_count:
            return None
        pagina = doc[numero - 1]
        zoom = ancho / pagina.rect.width
        return pagina.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("jpeg", jpg_quality=85)
