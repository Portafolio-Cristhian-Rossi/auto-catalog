"""Importa productos desde un CSV (el formato está en el README).

Uso:
    .venv\\Scripts\\python manage.py importar_productos
    .venv\\Scripts\\python manage.py importar_productos otro.csv --probar

Se puede correr varias veces: los productos se buscan por código, así que una segunda
corrida actualiza en lugar de duplicar. Si alguna fila tiene errores no se importa
nada y se listan todos los errores juntos.
"""

import csv
import io
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from inventario.models import FotoGrupo, FotoProducto, GrupoVersiones, Marca, Producto, TipoPieza
from respaldos import respaldo

CSV_POR_DEFECTO = settings.DATA_DIR / "migracion" / "productos.csv"
COLUMNAS_OBLIGATORIAS = {"codigo", "nombre", "sistema", "tipo_pieza"}
SI = {"si", "sí", "s", "x", "1", "true", "verdadero"}
NO = {"no", "n", "0", "false", "falso"}


class ErrorDeFila(Exception):
    pass


class Command(BaseCommand):
    help = "Importa (o actualiza) productos desde el CSV de la migración."

    def add_arguments(self, parser):
        parser.add_argument("csv", nargs="?", default=str(CSV_POR_DEFECTO))
        parser.add_argument(
            "--probar",
            action="store_true",
            help="Valida todo y muestra qué haría, sin guardar nada.",
        )
        parser.add_argument(
            "--reemplazar-fotos",
            action="store_true",
            help="Reemplaza las fotos de los productos por las del CSV (si no, solo se "
            "agregan a los que no tienen ninguna).",
        )

    def handle(self, *args, **opciones):
        ruta = Path(opciones["csv"])
        if not ruta.exists():
            raise CommandError(f"No existe {ruta}")
        filas = leer_csv(ruta)

        faltan = COLUMNAS_OBLIGATORIAS - set(filas[0]) if filas else COLUMNAS_OBLIGATORIAS
        if faltan:
            raise CommandError(f"Al CSV le faltan columnas: {', '.join(sorted(faltan))}")

        tipos = {
            (t.sistema.nombre.lower(), t.nombre.lower()): t
            for t in TipoPieza.objects.select_related("sistema")
        }
        datos, errores = [], []
        codigos_vistos = {}
        for numero, fila in enumerate(filas, start=2):  # la fila 1 es el encabezado
            try:
                d = interpretar(fila, tipos, ruta.parent)
            except ErrorDeFila as e:
                errores.append(f"fila {numero} ({fila.get('codigo') or 'sin código'}): {e}")
                continue
            if d["codigo"] in codigos_vistos:
                errores.append(
                    f"fila {numero}: el código {d['codigo']} ya está en la fila "
                    f"{codigos_vistos[d['codigo']]}"
                )
                continue
            codigos_vistos[d["codigo"]] = numero
            datos.append(d)

        if errores:
            for e in errores:
                self.stderr.write(e)
            raise CommandError(f"{len(errores)} filas con errores; no se importó nada.")

        if not opciones["probar"]:
            # Una importación pisa datos: sin backup previo, no se hace.
            try:
                backup = respaldo.hacer_backup("antes-de-importar")
            except respaldo.ErrorDeRespaldo as e:
                raise CommandError(f"No se importó nada porque falló el backup previo: {e}")
            self.stdout.write(f"Backup previo: {backup.ruta}")

        with transaction.atomic():
            resumen = guardar(
                datos,
                guardar_fotos=not opciones["probar"],
                reemplazar_fotos=opciones["reemplazar_fotos"],
            )
            logos = cargar_logos(ruta.parent / "marcas", guardar=not opciones["probar"])
            if opciones["probar"]:
                transaction.set_rollback(True)

        prefijo = "[PRUEBA, no se guardó nada] " if opciones["probar"] else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"{prefijo}{resumen['creados']} creados, {resumen['actualizados']} actualizados, "
                f"{resumen['fotos']} fotos agregadas, {resumen['revisar']} para revisar, "
                f"{resumen['sin_stock']} sin stock, {resumen['grupos']} productos con versiones."
            )
        )
        if logos:
            self.stdout.write(f"Logos cargados: {', '.join(logos)}")


def cargar_logos(carpeta, guardar=True):
    """Pone el logo a las marcas que no tienen: marcas/<Marca>.png junto al CSV.

    Nunca reemplaza un logo existente, para no pisar uno que el dueño subió en el panel.
    """
    if not carpeta.is_dir():
        return []
    cargados = []
    for archivo in sorted(carpeta.glob("*.png")):
        marca = Marca.objects.filter(nombre__iexact=archivo.stem).first()
        if marca is None or marca.logo:
            continue
        cargados.append(marca.nombre)
        if guardar:
            with open(archivo, "rb") as f:
                marca.logo.save(archivo.name, File(f))
    return cargados


def leer_csv(ruta):
    """Lee el CSV tal como lo deja Excel: en UTF-8 o ANSI, separado por ';' o ','."""
    crudo = ruta.read_bytes()
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("cp1252")
    primera = texto.partition("\n")[0]
    separador = ";" if primera.count(";") >= primera.count(",") else ","
    # StringIO y no splitlines(): una celda puede tener saltos de línea.
    lector = csv.DictReader(io.StringIO(texto), delimiter=separador)
    return [
        {(k or "").strip().lower(): (v or "").strip() for k, v in fila.items()}
        for fila in lector
        if any((v or "").strip() for v in fila.values())
    ]


def interpretar(fila, tipos, carpeta_csv):
    codigo = fila["codigo"].upper()
    if not codigo:
        raise ErrorDeFila("falta el código")
    if not fila["nombre"]:
        raise ErrorDeFila("falta el nombre")

    clave_tipo = (fila["sistema"].lower(), fila["tipo_pieza"].lower())
    if clave_tipo not in tipos:
        raise ErrorDeFila(
            f'no existe el tipo de pieza "{fila["sistema"]} › {fila["tipo_pieza"]}" '
            "(crealo en el panel o corregí el nombre)"
        )

    precio = None
    if fila.get("precio"):
        texto = fila["precio"].replace("US$", "").replace(" ", "")
        # "1.234,50" (Excel en español) o "8.57": la coma, si está, es el decimal.
        if "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        try:
            precio = Decimal(texto)
        except InvalidOperation:
            raise ErrorDeFila(f'precio inválido "{fila["precio"]}"')

    fecha_alta = None
    if fila.get("fecha_alta"):
        try:
            fecha_alta = date.fromisoformat(fila["fecha_alta"])
        except ValueError:
            raise ErrorDeFila(f'fecha inválida "{fila["fecha_alta"]}" (formato AAAA-MM-DD)')

    # Varias fotos separadas por "|", la primera es la principal.
    fotos = [carpeta_csv / f.strip() for f in fila.get("foto", "").split("|") if f.strip()]
    for foto in fotos:
        if not foto.exists():
            raise ErrorDeFila(f"no se encuentra la foto {foto}")

    return {
        "codigo": codigo,
        "nombre": fila["nombre"],
        "tipo_pieza": tipos[clave_tipo],
        "marca": fila.get("marca", ""),
        "vinetas": "\n".join(v.strip() for v in fila.get("vinetas", "").split("|") if v.strip()),
        "precio": precio,
        "fecha_alta": fecha_alta,
        "en_stock": si_no(fila.get("en_stock", ""), por_defecto=True, campo="en_stock"),
        "revisar": si_no(fila.get("revisar", ""), por_defecto=False, campo="revisar"),
        "nota_revision": fila.get("nota_revision", ""),
        "fotos": fotos,
        "grupo": fila.get("grupo", ""),
        "version": fila.get("version", ""),
        "grupo_vinetas": "\n".join(
            v.strip() for v in fila.get("grupo_vinetas", "").split("|") if v.strip()
        ),
    }


def si_no(valor, por_defecto, campo):
    valor = valor.lower()
    if not valor:
        return por_defecto
    if valor in SI:
        return True
    if valor in NO:
        return False
    raise ErrorDeFila(f'{campo} debe ser "si" o "no", no "{valor}"')


def guardar(datos, guardar_fotos, reemplazar_fotos=False):
    resumen = {"creados": 0, "actualizados": 0, "fotos": 0, "revisar": 0, "sin_stock": 0, "grupos": 0}
    marcas = {m.nombre.lower(): m for m in Marca.objects.all()}
    grupos = {}  # nombre → GrupoVersiones, de esta corrida

    for d in datos:
        marca = None
        if d["marca"]:
            marca = marcas.get(d["marca"].lower())
            if marca is None:
                marca = marcas[d["marca"].lower()] = Marca.objects.create(nombre=d["marca"])

        valores = {
            "nombre": d["nombre"],
            "tipo_pieza": d["tipo_pieza"],
            "marca": marca,
            "vinetas": d["vinetas"],
            "precio": d["precio"],
            "en_stock": d["en_stock"],
            "revisar": d["revisar"],
            "nota_revision": d["nota_revision"],
        }
        if d["fecha_alta"]:
            valores["fecha_alta"] = d["fecha_alta"]

        grupo, grupo_nuevo_en_corrida = None, False
        if d["grupo"]:
            grupo = grupos.get(d["grupo"])
            if grupo is None:
                grupo, _ = GrupoVersiones.objects.get_or_create(nombre=d["grupo"])
                grupo.vinetas = d["grupo_vinetas"]
                grupo.save()
                grupos[d["grupo"]] = grupo
                grupo_nuevo_en_corrida = True
                resumen["grupos"] += 1
        valores["grupo"] = grupo
        valores["version"] = d["version"] if grupo else ""

        producto, creado = Producto.objects.update_or_create(codigo=d["codigo"], defaults=valores)
        resumen["creados" if creado else "actualizados"] += 1
        resumen["revisar"] += d["revisar"]
        resumen["sin_stock"] += not d["en_stock"]

        # Las fotos de una versión son las de su ficha: van al grupo (una sola vez).
        # Sin --reemplazar-fotos solo se agregan donde no hay ninguna: así una segunda
        # corrida no duplica fotos ni pisa las que el dueño haya cambiado en el panel.
        if grupo:
            if reemplazar_fotos and guardar_fotos:
                borrar_fotos(producto.fotos.all())
            if grupo_nuevo_en_corrida:
                resumen["fotos"] += poner_fotos(
                    grupo, FotoGrupo, "grupo", d["fotos"], guardar_fotos, reemplazar_fotos
                )
        else:
            resumen["fotos"] += poner_fotos(
                producto, FotoProducto, "producto", d["fotos"], guardar_fotos, reemplazar_fotos
            )
    return resumen


def poner_fotos(duenio, modelo, campo, fotos, guardar_fotos, reemplazar):
    """Agrega las fotos a un producto o grupo. Devuelve cuántas agregó (o agregaría)."""
    if not fotos:
        return 0
    if duenio.fotos.exists():
        if not reemplazar:
            return 0
        if guardar_fotos:
            borrar_fotos(duenio.fotos.all())
    if guardar_fotos:
        for orden, ruta in enumerate(fotos):
            with open(ruta, "rb") as f:
                modelo.objects.create(**{campo: duenio}, orden=orden, imagen=File(f, name=ruta.name))
    return len(fotos)


def borrar_fotos(fotos):
    """Borra las fotos y sus archivos (si no, quedan huérfanos en data/media)."""
    for foto in list(fotos):
        foto.imagen.storage.delete(foto.imagen.name)
        foto.delete()
