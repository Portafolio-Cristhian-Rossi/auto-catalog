"""El diseño de un catálogo ya emitido: se guarda con él, para volver a usarlo."""

from .models import DisenoCatalogo, Imagen

# Colores, letra, recuadros y sellos.
ASPECTO = [
    "color_principal", "color_precio", "color_fondo", "color_whatsapp", "letra", "tamano_letra",
    "distribucion", "borde", "esquinas", "nuevo_texto", "nuevo_color", "nuevo_forma",
    "nuevo_esquina", "sin_stock_texto", "sin_stock_color", "sin_stock_forma", "sin_stock_esquina",
]
SELLOS_PROPIOS = ["nuevo_imagen", "sin_stock_imagen"]
# El nombre, el logo y el WhatsApp no van: un catálogo nuevo lleva siempre los de ahora,
# aunque copie el diseño de uno viejo. La portada está en el catálogo.
GUARDADOS = [*ASPECTO, "indice_con_bosquejo", "textos_sobre_imagenes", *SELLOS_PROPIOS]


def foto(diseno):
    """El diseño como datos que entran en un JSON. aperturas: [id de sistema, id de imagen]."""
    campos = {c: getattr(diseno, c) for c in GUARDADOS}
    return {
        "campos": campos | {c: getattr(diseno, c).name or "" for c in SELLOS_PROPIOS},
        "aperturas": [list(a) for a in diseno.aperturas.order_by("sistema").values_list("sistema_id", "imagen_id")],
    }


def aplicar(guardado):
    """El diseño de ahora con ese aspecto (sin guardar) y las imágenes de las secciones."""
    diseno = DisenoCatalogo.obtener()
    for campo, valor in guardado["campos"].items():
        if campo in GUARDADOS:
            setattr(diseno, campo, valor)
    # Las que se borraron después ya no están: esas secciones salen con fotos de productos.
    imagenes = Imagen.objects.in_bulk([i for _, i in guardado["aperturas"]])
    return diseno, {s: imagenes[i] for s, i in guardado["aperturas"] if i in imagenes}
