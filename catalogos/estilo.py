"""El aspecto del catálogo: pasa lo elegido en el diseño a variables y clases de CSS.

Con los valores por defecto sale el catálogo de siempre. La maquetación (6 fichas por
página) no cambia: solo cómo se ve cada ficha.
"""

import base64
import mimetypes
from pathlib import Path

from django.utils.safestring import mark_safe

NEGRO, BLANCO = "#1d1d1d", "#ffffff"

# Letras que trae Windows: no hay que instalar nada y quedan incrustadas en el PDF.
LETRAS = {
    "segoe": '"Segoe UI", Arial, sans-serif',
    "arial": "Arial, sans-serif",
    "verdana": "Verdana, Arial, sans-serif",
    "trebuchet": '"Trebuchet MS", Arial, sans-serif',
    "bahnschrift": "Bahnschrift, Arial, sans-serif",
    "georgia": "Georgia, serif",
}
# Las letras anchas se achican un poco en las etiquetas de la bici, que son angostas.
AJUSTE_ETIQUETA = {"verdana": "0.84", "georgia": "0.92"}
ESCALAS = {"chica": "0.92", "normal": "1", "grande": "1.12"}
RADIOS = {"rectas": "0", "suaves": "2.5mm", "redondas": "6mm"}


def _luz(color):
    canales = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def texto_sobre(color):
    """Blanco o negro, lo que se lea mejor encima de ese color."""
    return BLANCO if 1.05 / (_luz(color) + 0.05) >= 4 else NEGRO


def _uri(archivo):
    """Dirección de una imagen subida; si todavía no se guardó (vista previa), va adentro."""
    if not archivo:
        return ""
    if not archivo._committed:
        return uri_sin_guardar(archivo)
    ruta = Path(archivo.path)
    return ruta.as_uri() if ruta.exists() else ""


def uri_sin_guardar(archivo):
    archivo.seek(0)
    tipo = mimetypes.guess_type(archivo.name)[0] or "image/png"
    return f"data:{tipo};base64,{base64.b64encode(archivo.read()).decode()}"


def para_plantilla(diseno):
    fondo_oscuro = texto_sobre(diseno.color_fondo) == BLANCO
    nuevo = {
        "texto": diseno.nuevo_texto,
        "imagen": _uri(diseno.nuevo_imagen),
        "forma": diseno.nuevo_forma,
        "esquina": diseno.nuevo_esquina,
    }
    sin_stock = {
        "texto": diseno.sin_stock_texto,
        "imagen": _uri(diseno.sin_stock_imagen),
        "forma": diseno.sin_stock_forma,
        "esquina": diseno.sin_stock_esquina,
    }
    # Una imagen propia o una etiqueta van en una esquina de la foto; las franjas, cruzadas.
    sin_stock["en_esquina"] = bool(sin_stock["imagen"]) or sin_stock["forma"] == "etiqueta"
    # Si los dos caen en la misma esquina, queda el que más importa: que no hay.
    sin_stock["tapa_nuevo"] = sin_stock["en_esquina"] and sin_stock["esquina"] == nuevo["esquina"]
    return {
        "variables": {
            "principal": diseno.color_principal,
            "sobre-principal": texto_sobre(diseno.color_principal),
            "precio": diseno.color_precio,
            "sobre-precio": texto_sobre(diseno.color_precio),
            "whatsapp": diseno.color_whatsapp,
            "sobre-whatsapp": texto_sobre(diseno.color_whatsapp),
            "fondo-pagina": diseno.color_fondo,
            # La portada sin imagen lleva un gris muy claro, salvo que se elija otro fondo.
            "fondo-portada": "#f5f5f3" if diseno.color_fondo == BLANCO else diseno.color_fondo,
            "texto-pagina": BLANCO if fondo_oscuro else NEGRO,
            "gris-pagina": "#d5d5d5" if fondo_oscuro else "#6b6b6b",
            "whatsapp-pagina": BLANCO if fondo_oscuro else diseno.color_whatsapp,
            # La bici es negra: sobre una página oscura necesita un recuadro claro.
            "fondo-bosquejo": BLANCO if fondo_oscuro else "transparent",
            "ajuste-etiqueta": AJUSTE_ETIQUETA.get(diseno.letra, "1"),
            "nuevo": diseno.nuevo_color,
            "sobre-nuevo": texto_sobre(diseno.nuevo_color),
            "sin-stock": diseno.sin_stock_color,
            "sobre-sin-stock": texto_sobre(diseno.sin_stock_color),
            "letra": mark_safe(LETRAS[diseno.letra]),  # de nuestra lista, no del usuario
            "escala": ESCALAS[diseno.tamano_letra],
            "radio": RADIOS[diseno.esquinas],
        },
        "clases": f"foto-{diseno.distribucion} borde-{diseno.borde}",
        "nuevo": nuevo,
        "sin_stock": sin_stock,
    }
