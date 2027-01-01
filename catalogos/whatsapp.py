"""Los links "Pedir" del catálogo: abren WhatsApp con el mensaje ya escrito.

Son links comunes de wa.me, así que andan en cualquier lector de PDF y no necesitan
servidor. Cada uno es un mensaje aparte: el PDF no puede juntar varios productos.
"""

import re
from urllib.parse import quote

from django.core.exceptions import ValidationError
from django.utils.formats import number_format


def limpiar_numero(texto):
    """El número como lo pide wa.me: solo dígitos y con código de país. Vacío queda vacío."""
    texto = texto.strip()
    if not texto:
        return ""
    if not re.fullmatch(r"\+?[\d\s().-]+", texto):
        raise ValidationError("Escribí solo el número, por ejemplo +598 99 123 456.")
    numero = re.sub(r"\D", "", texto).removeprefix("00")
    if numero.startswith("0"):
        raise ValidationError(
            "Falta el código de país: va adelante y sin el 0 inicial, por ejemplo +598 99 123 456."
        )
    if not 10 <= len(numero) <= 15:
        raise ValidationError(
            "El número no parece completo. Va con código de país, por ejemplo +598 99 123 456."
        )
    return numero


def link(numero, texto):
    return f"https://wa.me/{numero}?text={quote(texto, safe='')}"


def link_general(numero, fecha):
    return link(numero, f"¡Hola! Estoy viendo el catálogo del {fecha:%d/%m/%Y} y quería consultar.")


def link_pedido(numero, producto, fecha):
    """fecha: la del catálogo, para notar si el cliente está mirando precios viejos."""
    nombre = producto.nombre
    if producto.grupo and producto.version:
        nombre = f"{producto.grupo.nombre} - {producto.version}"
    renglon = f"• {nombre} (código {producto.codigo})"
    if producto.precio is not None:
        renglon += f", US$ {number_format(producto.precio, 2)}"
    if producto.en_stock:
        lineas = ["¡Hola! Quiero pedir:", renglon, "Cantidad: 1"]
    else:
        lineas = ["¡Hola! ¿Cuándo vuelve a entrar este producto?", renglon]
    return link(numero, "\n".join([*lineas, f"Catálogo del {fecha:%d/%m/%Y}"]))
