"""Los dibujos de la bici: los incluidos, los que se suben y el cambio de uno a otro."""

import re

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from PIL import Image, ImageOps

from .models import Dibujo, PuntoBosquejo

FOTOS = ["png", "jpg", "jpeg", "webp"]

# Dónde cae cada sección (por nombre) en los dibujos incluidos, en % del dibujo. Las que
# no figuran quedan donde estaban en el dibujo anterior.
COMUNES = {
    "Accesorios": (25.0, 42.8),
    "Asiento": (39.8, 27.0),
    "Cables y forros": (55.5, 35.0),
    "Dirección y cabina": (74.5, 29.3),
    "Ruedas": (13.0, 77.6),
    "Transmisión": (47.0, 63.2),
    "Frenos": (79.9, 56.2),
}
PARTES = {
    "clasica": COMUNES,
    "montana": COMUNES | {"Dirección y cabina": (72.0, 27.4)},
    "ruta": COMUNES | {"Dirección y cabina": (75.6, 28.0)},
    "paseo": COMUNES | {
        "Accesorios": (25.0, 39.0), "Cables y forros": (57.7, 42.8), "Dirección y cabina": (65.0, 20.8),
    },
    "electrica": COMUNES | {"Dirección y cabina": (73.0, 27.9)},
}


def validar_foto(archivo):
    """La foto, comprobada de verdad (no solo por el nombre)."""
    if not archivo:
        raise ValidationError("Elegí un archivo.")
    FileExtensionValidator(FOTOS, "Ese archivo no sirve: tiene que ser PNG, JPG o WEBP.")(archivo)
    return forms.ImageField(error_messages={"invalid_image": "Ese archivo no es una imagen."}).clean(archivo)


def proporcion_de_svg(texto):
    """Ancho / alto según la etiqueta <svg>, o None si no lo dice."""
    etiqueta = re.search(r"<svg\b[^>]*>", texto)
    if not etiqueta:
        return None
    medidas = re.search(r"""\bviewBox\s*=\s*["']([^"']+)["']""", etiqueta[0])
    if medidas:
        valores = re.split(r"[\s,]+", medidas[1].strip())[2:]
    else:
        valores = [
            m[1] for lado in ("width", "height")
            if (m := re.search(rf"""\s{lado}\s*=\s*["']\s*([\d.]+)(?:px)?\s*["']""", etiqueta[0]))
        ]
    try:
        ancho, alto = (float(v) for v in valores)
        return ancho / alto if ancho > 0 and alto > 0 else None
    except ValueError:
        return None


def medir(archivo):
    """Ancho / alto del archivo subido. Con error de validación si no es un dibujo."""
    if archivo and archivo.name.lower().endswith(".svg"):
        proporcion = proporcion_de_svg(archivo.read().decode("utf-8", "ignore"))
        archivo.seek(0)
        if not proporcion:
            raise ValidationError("Ese SVG no se puede usar: no dice qué medidas tiene.")
        return proporcion
    archivo = validar_foto(archivo)
    with Image.open(archivo) as im:
        ancho, alto = ImageOps.exif_transpose(im).size  # las fotos del celular vienen giradas
    archivo.seek(0)
    return ancho / alto


def agregar(archivo):
    proporcion = medir(archivo)
    nombre = re.sub(r"\.[^.]+$", "", archivo.name)[:80].strip() or "Dibujo"
    return Dibujo.objects.create(nombre=nombre, archivo=archivo, proporcion=proporcion)


def usar(diseno, nuevo):
    """Cambia el dibujo. La primera vez, los recuadros arrancan donde estaban en el anterior."""
    if not nuevo.usado:
        partes = PARTES.get(nuevo.incluido, {})
        for p in diseno.dibujo.puntos.select_related("sistema"):
            p.pk, p._state.adding, p.dibujo = None, True, nuevo
            if p.tiene_parte:
                p.parte_x, p.parte_y = partes.get(p.sistema.nombre, (p.parte_x, p.parte_y))
            p.save()
        nuevo.usado = True
        nuevo.save(update_fields=["usado"])
    diseno.dibujo = nuevo
    diseno.save(update_fields=["dibujo"])


def ubicar(dibujo, sistema, x, y, px=None, py=None):
    return PuntoBosquejo.objects.update_or_create(
        dibujo=dibujo, sistema=sistema,
        defaults={"etiqueta_x": x, "etiqueta_y": y, "parte_x": px, "parte_y": py},
    )
