"""Inventario: la lista de productos y, al costado, la ficha del que se elige.

En la pantalla una ficha es lo mismo que en el catálogo: un producto suelto o un grupo con
sus versiones. Su clave es "p" + id del producto o "g" + id del grupo.
"""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import Http404
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.formats import number_format
from django.views.decorators.http import require_GET, require_POST

from catalogos.dibujos import validar_foto
from catalogos.generador import MAXIMO_FOTOS_FICHA
from catalogos.models import ItemCatalogo
from inventario.models import (
    Atributo,
    FotoGrupo,
    FotoProducto,
    GrupoVersiones,
    Marca,
    Producto,
    Sistema,
    TamanoFicha,
    TipoPieza,
    ValorAtributo,
)

from .acciones import deshacer, objeto, recordar, responder

CENTAVO = Decimal("0.01")
ACTIVO, DISCONTINUADO = Producto.Estado.ACTIVO, Producto.Estado.DISCONTINUADO


@require_GET
def pantalla(request):
    return render(request, "panel/productos.html", {"estado": estado()})


@require_POST
def accion(request, cual):
    return responder(request, ACCIONES, cual, estado)


# --- Cómo está todo ---------------------------------------------------------------------


def estado():
    return {
        "fichas": fichas(),
        "partes": [
            {
                "id": s.pk, "nombre": s.nombre,
                "tipos": [
                    {
                        "id": t.pk, "nombre": t.nombre,
                        "medidas": [{"id": a.pk, "nombre": str(a)} for a in t.atributos.all()],
                    }
                    for t in s.tipos.all()
                ],
            }
            for s in Sistema.objects.prefetch_related("tipos__atributos")
        ],
        "marcas": [
            {"id": m.pk, "nombre": m.nombre, "logo": m.logo.url if m.logo else ""}
            for m in Marca.objects.all()
        ],
        "sin_stock": Producto.objects.sin_stock().count(),
        "maximo_fotos": MAXIMO_FOTOS_FICHA,
    }


def fichas():
    productos = (
        Producto.objects.select_related("grupo")
        .prefetch_related("fotos", "grupo__fotos", "valores")
        .order_by("tipo_pieza__sistema__orden", "tipo_pieza__orden", "nombre", "pk")
    )
    por_clave = {}
    for p in productos:
        por_clave.setdefault(f"g{p.grupo_id}" if p.grupo_id else f"p{p.pk}", []).append(p)
    return [_ficha(clave, versiones) for clave, versiones in por_clave.items()]


def _ficha(clave, versiones):
    primera = versiones[0]
    principal = primera.grupo or primera
    fotos = _fotos(primera.grupo, versiones)
    en_venta = [v for v in versiones if v.estado == ACTIVO]
    falta = [] if fotos else ["la foto"]
    if any(v.precio is None for v in en_venta):
        falta.append("el precio")
    para_revisar = [v for v in versiones if v.revisar]
    notas = dict.fromkeys(v.nota_revision.strip() for v in para_revisar if v.nota_revision.strip())
    return {
        "clave": clave,
        "nombre": principal.nombre,
        "tipo": primera.tipo_pieza_id,
        "marca": primera.marca_id,
        "vinetas": principal.vinetas,
        "tamano": principal.tamano_ficha,
        "alta": primera.fecha_alta.isoformat(),
        "nuevo": any(v.es_nuevo for v in en_venta),
        "discontinuada": not en_venta,
        "falta": falta if en_venta else [],
        "revisar": bool(para_revisar),
        "nota": " ".join(notas),
        "con_versiones": primera.grupo_id is not None,
        "fotos": [{"id": _clave_foto(f), "url": f.imagen.url} for f in fotos],
        "versiones": [
            {
                "id": v.pk, "version": v.version, "codigo": v.codigo,
                "precio": None if v.precio is None else str(v.precio),
                "en_stock": v.en_stock, "discontinuada": v.estado != ACTIVO,
                "medidas": {m.atributo_id: m.valor for m in v.valores.all()},
            }
            for v in versiones
        ],
    }


def _fotos(grupo, versiones):
    """Las mismas que usa el catálogo: las del grupo o, si no tiene, las de la primera versión con fotos."""
    de_grupo = list(grupo.fotos.all()) if grupo else []
    return de_grupo or next((fs for v in versiones if (fs := list(v.fotos.all()))), [])


def _clave_foto(foto):
    return f"{'g' if isinstance(foto, FotoGrupo) else 'p'}{foto.pk}"


def para_completar():
    """Cuántas fichas en venta no tienen foto o precio, o están marcadas para revisar."""
    return sum(1 for f in fichas() if not f["discontinuada"] and (f["falta"] or f["revisar"]))


# --- Leer lo que mandó la pantalla --------------------------------------------------------


def _versiones(clave):
    """Los productos de una ficha; el primero es el que la representa."""
    if not re.fullmatch(r"[gp]\d{1,15}", clave):
        raise Http404
    filtro = {"grupo" if clave[0] == "g" else "pk": clave[1:]}
    versiones = list(
        Producto.objects.filter(**filtro).select_related("grupo", "tipo_pieza").order_by("nombre", "pk")
    )
    if not versiones:
        raise Http404
    return versiones


def _elegidos(datos):
    """Los productos a cambiar (una versión sola o las fichas marcadas) y cómo nombrarlos."""
    if datos.get("producto"):
        p = objeto(Producto, datos["producto"])
        return [p], f"{p.nombre} {p.version}".strip()
    claves = datos.getlist("fichas")
    if not claves or not all(re.fullmatch(r"[gp]\d{1,15}", c) for c in claves):
        raise Http404
    productos = list(
        Producto.objects.select_related("grupo").filter(
            Q(grupo__in=[c[1:] for c in claves if c[0] == "g"])
            | Q(pk__in=[c[1:] for c in claves if c[0] == "p"])
        )
    )
    if not productos:
        raise Http404
    if len(claves) > 1:
        return productos, f"{len(claves)} productos"
    return productos, (productos[0].grupo or productos[0]).nombre


def _nombre(texto):
    nombre = " ".join(texto.split())
    if not nombre:
        raise ValidationError("Escribí un nombre.")
    if len(nombre) > 150:
        raise ValidationError("El nombre es demasiado largo.")
    return nombre


def _codigo(texto, menos=None):
    codigo = texto.strip()
    if not codigo:
        raise ValidationError("Escribí el código.")
    if len(codigo) > 30:
        raise ValidationError("El código es demasiado largo.")
    otro = Producto.objects.filter(codigo__iexact=codigo).exclude(pk=menos).first()
    if otro:
        raise ValidationError(f"El código {codigo} ya lo tiene {otro.nombre}.")
    return codigo


def _precio(texto):
    """"1.250,50", "1250.5" o "US$ 1.250". Vacío: sin precio."""
    texto = re.sub(r"US\$|\s", "", texto, flags=re.IGNORECASE)
    if not texto:
        return None
    if "," in texto or re.fullmatch(r"\d{1,3}(\.\d{3})+", texto):
        texto = texto.replace(".", "").replace(",", ".")
    if not re.fullmatch(r"\d{1,12}(\.\d*)?|\.\d+", texto):
        raise ValidationError("Ese precio no se entiende. Escribilo como 1250,50.")
    return _redondear(Decimal(texto))


def _redondear(precio):
    precio = precio.quantize(CENTAVO, ROUND_HALF_UP)
    if precio >= 10**8:
        raise ValidationError("Ese precio es demasiado grande.")
    return precio


def _marca_nueva(texto):
    nombre = " ".join(texto.split())
    if not nombre:
        raise ValidationError("Escribí el nombre de la marca.")
    if len(nombre) > 60:
        raise ValidationError("El nombre de la marca es demasiado largo.")
    # En Python: SQLite no iguala mayúsculas con tilde.
    igual = next((m for m in Marca.objects.all() if m.nombre.casefold() == nombre.casefold()), None)
    return igual or Marca.objects.create(nombre=nombre)


def _guardar(producto, *campos):
    producto.save(update_fields=[*campos, "modificado"])


# --- Agregar y cambiar --------------------------------------------------------------------


def agregar(request, datos):
    nombre = _nombre(datos.get("nombre", ""))
    if not datos.get("tipo"):
        raise ValidationError("Elegí el tipo de pieza.")
    tipo = objeto(TipoPieza, datos["tipo"])
    codigo, precio = _codigo(datos.get("codigo", "")), _precio(datos.get("precio", ""))
    fotos = [validar_foto(f) for f in request.FILES.getlist("fotos")]
    if datos.get("marca_nueva"):
        marca = _marca_nueva(datos["marca_nueva"])
    else:
        marca = objeto(Marca, datos["marca"]) if datos.get("marca") else None
    p = Producto.objects.create(
        nombre=nombre, tipo_pieza=tipo, codigo=codigo, precio=precio, marca=marca,
        vinetas=datos.get("vinetas", "").strip(), en_stock=datos.get("en_stock") != "0",
    )
    for orden, foto in enumerate(fotos):
        FotoProducto.objects.create(producto=p, imagen=foto, orden=orden)
    request.ficha = f"p{p.pk}"
    return f"{nombre} se agregó."


def cambiar(request, datos):
    """Un campo de la ficha (vale para todas sus versiones) o de una versión sola."""
    campo, valor = datos.get("campo"), datos.get("valor", "")
    if campo in DE_VERSION:
        p = objeto(Producto, datos.get("producto"))
        return DE_VERSION[campo](p, valor)
    if campo not in DE_FICHA:
        raise Http404
    return DE_FICHA[campo](request, _versiones(datos.get("ficha", "")), valor) or "Guardado"


def _cambiar_codigo(p, valor):
    p.codigo = _codigo(valor, menos=p.pk)
    _guardar(p, "codigo")
    return "Guardado"


def _cambiar_precio(p, valor):
    p.precio = _precio(valor)
    _guardar(p, "precio")
    nombre = f"{p.nombre} {p.version}".strip()
    return f"{nombre}: " + ("sin precio" if p.precio is None else f"US$ {number_format(p.precio, 2)}")


def _cambiar_version(p, valor):
    p.version = _version(valor)
    _guardar(p, "version")
    return "Guardado"


def _version(texto):
    version = " ".join(texto.split())
    if not version:
        raise ValidationError("Escribí qué versión es, por ejemplo la medida o el color.")
    if len(version) > 80:
        raise ValidationError("El nombre de la versión es demasiado largo.")
    return version


def _cambiar_nombre(request, versiones, valor):
    nombre, grupo = _nombre(valor), versiones[0].grupo
    anterior = (grupo or versiones[0]).nombre
    if grupo:
        grupo.nombre = nombre
        grupo.save(update_fields=["nombre"])
    for v in versiones:
        if v.nombre == anterior:  # una versión puede tener un nombre propio
            v.nombre = nombre
            _guardar(v, "nombre")


def _cambiar_vinetas(request, versiones, valor):
    principal = versiones[0].grupo or versiones[0]
    principal.vinetas = valor.replace("\r\n", "\n").strip()
    principal.save()


def _cambiar_tamano(request, versiones, valor):
    if valor not in TamanoFicha.values:
        raise Http404
    principal = versiones[0].grupo or versiones[0]
    principal.tamano_ficha = valor
    principal.save()


def _cambiar_marca(request, versiones, valor):
    _poner_marca(versiones, objeto(Marca, valor) if valor else None)


def _cambiar_marca_nueva(request, versiones, valor):
    _poner_marca(versiones, _marca_nueva(valor))


def _poner_marca(versiones, marca):
    for v in versiones:
        v.marca = marca
        _guardar(v, "marca")


def _cambiar_tipo(request, versiones, valor):
    """Las medidas son de cada tipo: pasan las que el tipo nuevo también tiene."""
    tipo = objeto(TipoPieza, valor)
    valores = list(ValorAtributo.objects.filter(producto__in=versiones).select_related("atributo"))
    recordar(request, [*versiones, *valores])
    nuevos = {a.nombre: a for a in tipo.atributos.all()}
    for v in versiones:
        v.tipo_pieza = tipo
        _guardar(v, "tipo_pieza")
    perdidas = 0
    for m in valores:
        if m.atributo.nombre in nuevos:
            m.atributo = nuevos[m.atributo.nombre]
            m.save(update_fields=["atributo"])
        else:
            m.delete()
            perdidas += 1
    return f"Ahora es {tipo.nombre}." + (" Se sacaron las medidas que ese tipo no usa." if perdidas else "")


def _cambiar_alta(request, versiones, valor):
    try:
        fecha = parse_date(valor)
    except ValueError:
        fecha = None
    if fecha is None:
        raise ValidationError("Esa fecha no existe.")
    for v in versiones:
        v.fecha_alta = fecha
        _guardar(v, "fecha_alta")


def _cambiar_nota(request, versiones, valor):
    """Con una nota queda para revisar; sin nota, revisado."""
    nota = valor.strip()
    for i, v in enumerate(versiones):
        v.nota_revision = nota if i == 0 else ""
        v.revisar = bool(nota) and i == 0
        _guardar(v, "nota_revision", "revisar")
    return "Quedó para revisar." if nota else "Listo, ya no está para revisar."


DE_VERSION = {"codigo": _cambiar_codigo, "precio": _cambiar_precio, "version": _cambiar_version}
DE_FICHA = {
    "nombre": _cambiar_nombre, "vinetas": _cambiar_vinetas, "tamano": _cambiar_tamano,
    "marca": _cambiar_marca, "marca_nueva": _cambiar_marca_nueva, "tipo": _cambiar_tipo,
    "alta": _cambiar_alta, "nota": _cambiar_nota,
}


def medida(request, datos):
    p = objeto(Producto, datos.get("producto"))
    atributo = objeto(Atributo, datos.get("medida"))
    if atributo.tipo_pieza_id != p.tipo_pieza_id:
        raise Http404
    valor = " ".join(datos.get("valor", "").split())
    if len(valor) > 60:
        raise ValidationError("Esa medida es demasiado larga.")
    if valor:
        ValorAtributo.objects.update_or_create(producto=p, atributo=atributo, defaults={"valor": valor})
    else:
        ValorAtributo.objects.filter(producto=p, atributo=atributo).delete()
    return "Guardado"


# --- Uno o varios a la vez ------------------------------------------------------------------


def _si_o_no(datos):
    """El valor que tiene que quedar, no "cambialo": repetir el pedido no lo invierte."""
    if datos.get("valor") not in ("0", "1"):
        raise Http404
    return datos["valor"] == "1"


def _actualizar(productos, **campos):
    Producto.objects.filter(pk__in=[p.pk for p in productos]).update(modificado=timezone.now(), **campos)


def stock(request, datos):
    hay = _si_o_no(datos)
    productos, quienes = _elegidos(datos)
    if len(productos) > 1:
        recordar(request, productos)
    _actualizar(productos, en_stock=hay)
    return f"{quienes}: {'hay stock' if hay else 'sin stock'}"


def discontinuar(request, datos):
    sacar = _si_o_no(datos)
    productos, quienes = _elegidos(datos)
    recordar(request, productos)
    _actualizar(productos, estado=DISCONTINUADO if sacar else ACTIVO)
    if sacar:
        return f"{quienes}: no sale más en el catálogo. No se borró: está en Discontinuados."
    return f"{quienes}: vuelve al catálogo."


def porcentaje(request, datos):
    """Sube o baja los precios: 10 es un 10 % más; -5, un 5 % menos."""
    try:
        cuanto = Decimal(datos.get("valor", "").replace("%", "").replace(",", ".").strip())
    except InvalidOperation:
        cuanto = Decimal(0)
    if not cuanto.is_finite() or not cuanto or not -100 < cuanto <= 1000:
        raise ValidationError("Escribí un porcentaje, por ejemplo 10 para subir o -5 para bajar.")
    productos, quienes = _elegidos(datos)
    con_precio = [p for p in productos if p.precio is not None]
    if not con_precio:
        raise ValidationError("No hay precios para cambiar.")
    recordar(request, con_precio)
    ahora = timezone.now()
    for p in con_precio:
        p.precio, p.modificado = _redondear(p.precio * (100 + cuanto) / 100), ahora
    Producto.objects.bulk_update(con_precio, ["precio", "modificado"], batch_size=200)
    return f"{quienes}: {'+' if cuanto > 0 else ''}{number_format(cuanto)} % en el precio."


def eliminar(request, datos):
    versiones = _versiones(datos.get("ficha", ""))
    nombre, grupo = (versiones[0].grupo or versiones[0]).nombre, versiones[0].grupo
    _borrar(request, versiones, grupo)
    return f"Se eliminó {nombre}."


def _borrar(request, productos, grupo=None):
    """Borra dejando recordado todo lo que se va con ellos, y en qué catálogos estaban."""
    suyos = {"producto__in": productos}
    recordar(request, [
        *([grupo, *grupo.fotos.all()] if grupo else []),
        *productos,
        *FotoProducto.objects.filter(**suyos),
        *ValorAtributo.objects.filter(**suyos),
        *ItemCatalogo.objects.filter(**suyos),
    ])
    Producto.objects.filter(pk__in=[p.pk for p in productos]).delete()
    if grupo:
        grupo.delete()


# --- Versiones ------------------------------------------------------------------------------


def con_versiones(request, datos):
    """El producto pasa a ser la primera versión de un grupo, que se queda con lo compartido."""
    p = _versiones(datos.get("ficha", ""))[0]
    if p.grupo:
        raise Http404
    grupo = GrupoVersiones.objects.create(nombre=p.nombre, vinetas=p.vinetas, tamano_ficha=p.tamano_ficha)
    _pasar_fotos(p.fotos.all(), FotoGrupo, grupo=grupo)
    p.grupo, p.vinetas, p.tamano_ficha = grupo, "", TamanoFicha.AUTOMATICO
    _guardar(p, "grupo", "vinetas", "tamano_ficha")
    request.ficha = f"g{grupo.pk}"
    return ""


def sin_versiones(request, datos):
    """Al revés: la única versión que queda vuelve a ser un producto suelto."""
    versiones = _versiones(datos.get("ficha", ""))
    p, grupo = versiones[0], versiones[0].grupo
    if grupo is None or len(versiones) > 1:
        raise Http404
    antes = [grupo, *grupo.fotos.all(), p]
    nuevas = _pasar_fotos(grupo.fotos.all(), FotoProducto, producto=p)
    recordar(request, antes, creados=nuevas)
    p.nombre = f"{grupo.nombre} {p.version}".strip()[:150]
    p.vinetas, p.tamano_ficha, p.grupo, p.version = grupo.vinetas, grupo.tamano_ficha, None, ""
    _guardar(p, "nombre", "vinetas", "tamano_ficha", "grupo", "version")
    grupo.delete()
    request.ficha = f"p{p.pk}"
    return f"{p.nombre} quedó como un producto solo."


def _pasar_fotos(fotos, modelo, **destino):
    fotos = list(fotos)
    nuevas = [modelo.objects.create(imagen=f.imagen.name, orden=i, **destino) for i, f in enumerate(fotos)]
    for f in fotos:
        f.delete()
    return nuevas


def agregar_version(request, datos):
    modelo = _versiones(datos.get("ficha", ""))[0]
    if modelo.grupo is None:
        raise Http404
    version = _version(datos.get("version", ""))
    Producto.objects.create(
        grupo=modelo.grupo, nombre=modelo.grupo.nombre, tipo_pieza=modelo.tipo_pieza, marca=modelo.marca,
        version=version, codigo=_codigo(datos.get("codigo", "")), precio=_precio(datos.get("precio", "")),
    )
    return f"{version} se agregó."


def quitar_version(request, datos):
    p = objeto(Producto, datos.get("producto"))
    if p.grupo is None or p.grupo.versiones.count() < 2:
        raise ValidationError("Es la única versión que queda.")
    _borrar(request, [p])
    return f"Se eliminó {p.version or p.codigo}."


# --- Fotos ----------------------------------------------------------------------------------


def _fotos_para_cambiar(datos):
    """Las fotos de la ficha, el modelo que las guarda y a quién pertenecen.

    Si un grupo estaba usando las fotos de una versión, primero pasan a ser del grupo: si no,
    al agregarle una dejarían de verse las otras. El último valor son las fotos que eso creó.
    """
    versiones = _versiones(datos.get("ficha", ""))
    grupo = versiones[0].grupo
    fotos = _fotos(grupo, versiones)
    elegida = None
    if datos.get("foto"):
        elegida = next((i for i, f in enumerate(fotos) if _clave_foto(f) == datos["foto"]), None)
        if elegida is None:
            raise Http404
    nuevas, antes = [], list(fotos)
    if grupo and fotos and isinstance(fotos[0], FotoProducto):
        antes = list(FotoProducto.objects.filter(pk__in=[f.pk for f in fotos]))
        fotos = nuevas = _pasar_fotos(fotos, FotoGrupo, grupo=grupo)
    destino = (FotoGrupo, {"grupo": grupo}) if grupo else (FotoProducto, {"producto": versiones[0]})
    return fotos, elegida, destino, antes, nuevas


def agregar_fotos(request, datos):
    subidas = [validar_foto(f) for f in request.FILES.getlist("fotos")]
    if not subidas:
        raise ValidationError("Elegí un archivo.")
    fotos, _, (modelo, duenio), _, _ = _fotos_para_cambiar(datos)
    desde = max((f.orden for f in fotos), default=-1) + 1
    for i, foto in enumerate(subidas):
        modelo.objects.create(imagen=foto, orden=desde + i, **duenio)
    return "Foto agregada." if len(subidas) == 1 else f"{len(subidas)} fotos agregadas."


def quitar_foto(request, datos):
    fotos, elegida, _, antes, nuevas = _fotos_para_cambiar(datos)
    if elegida is None:
        raise Http404
    recordar(request, antes, creados=nuevas)
    fotos[elegida].delete()
    return "Se quitó la foto."


def mover_foto(request, datos):
    fotos, elegida, *_ = _fotos_para_cambiar(datos)
    lugar = datos.get("lugar", "")
    if elegida is None or not lugar.isdecimal() or len(lugar) > 6 or int(lugar) >= len(fotos):
        raise Http404
    fotos.insert(int(lugar), fotos.pop(elegida))
    for orden, f in enumerate(fotos):
        f.orden = orden
        f.save(update_fields=["orden"])
    return ""


ACCIONES = {
    "agregar": agregar, "cambiar": cambiar, "medida": medida, "stock": stock,
    "discontinuar": discontinuar, "porcentaje": porcentaje, "eliminar": eliminar,
    "con-versiones": con_versiones, "sin-versiones": sin_versiones,
    "agregar-version": agregar_version, "quitar-version": quitar_version,
    "agregar-fotos": agregar_fotos, "quitar-foto": quitar_foto, "mover-foto": mover_foto,
    "deshacer": deshacer,
}
