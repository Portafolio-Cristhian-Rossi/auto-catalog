"""El bosquejo de la bici del índice: una imagen con una etiqueta por sección.

Lo usan el PDF y el editor del panel con la misma plantilla (_bosquejo.html): las
posiciones son porcentajes de la imagen y los tamaños de las etiquetas, unidades
relativas al ancho del bosquejo (cqw), así que lo que se acomoda en el editor es lo que
sale impreso.
"""

from dataclasses import dataclass

from django.templatetags.static import static
from PIL import Image as ImagenPIL

from .models import BOSQUEJO_ESTANDAR, BOSQUEJO_ESTANDAR_PROPORCION, BOSQUEJO_ESTANDAR_URL

# Lugar máximo del bosquejo en la página del índice (mm).
ANCHO_MAXIMO = 182
ALTO_MAXIMO = 150


@dataclass
class Etiqueta:
    sistema_id: int
    numero: int
    nombre: str
    enlace: str  # "#seccion-3" en el PDF
    foto: str = ""
    pagina: int | None = None
    etiqueta_x: float = 50
    etiqueta_y: float = 50
    parte_x: float | None = None
    parte_y: float | None = None
    visible: bool = True

    @property
    def tiene_parte(self):
        return self.parte_x is not None and self.parte_y is not None

    # Con punto decimal siempre: el idioma "es" escribiría "12,5" y el CSS no lo entiende.
    @property
    def ex(self):
        return f"{self.etiqueta_x:.2f}"

    @property
    def ey(self):
        return f"{self.etiqueta_y:.2f}"

    @property
    def px(self):
        return f"{self.parte_x:.2f}" if self.parte_x is not None else ""

    @property
    def py(self):
        return f"{self.parte_y:.2f}" if self.parte_y is not None else ""


def proporcion(diseno):
    """Ancho / alto de la imagen del bosquejo."""
    if diseno.imagen_indice:
        with ImagenPIL.open(diseno.imagen_indice.imagen.path) as im:
            return im.width / im.height
    return BOSQUEJO_ESTANDAR_PROPORCION


def url_de_imagen(diseno):
    """Para el editor (navegador)."""
    if diseno.imagen_indice:
        return diseno.imagen_indice.imagen.url
    return static(BOSQUEJO_ESTANDAR_URL)


def medidas_en_pagina(prop):
    """Ancho, alto y margen izquierdo (mm) del bosquejo centrado en la página A4."""
    ancho = min(ANCHO_MAXIMO, ALTO_MAXIMO * prop)
    alto = ancho / prop
    return ancho, alto, (210 - ancho) / 2


def para_pdf(diseno, secciones, imagen_de_pagina):
    """Lo que necesita la página del índice, o None si va sin bosquejo.

    imagen_de_pagina: la función del generador que prepara una imagen de la biblioteca.
    """
    if not diseno.indice_con_bosquejo:
        return None
    puntos = {p.sistema_id: p for p in diseno.puntos.all()}
    etiquetas = []
    for seccion in secciones:
        punto = puntos.get(seccion.sistema.pk)
        if punto is None:  # sin ubicar en el bosquejo: queda solo en la lista
            continue
        etiquetas.append(
            Etiqueta(
                sistema_id=seccion.sistema.pk,
                numero=seccion.numero,
                nombre=seccion.sistema.nombre,
                enlace=f"#seccion-{seccion.numero}",
                foto=seccion.fotos_portada[0] if seccion.fotos_portada else "",
                pagina=seccion.pagina,
                etiqueta_x=punto.etiqueta_x,
                etiqueta_y=punto.etiqueta_y,
                parte_x=punto.parte_x,
                parte_y=punto.parte_y,
            )
        )
    prop = proporcion(diseno)
    ancho, alto, izquierda = medidas_en_pagina(prop)
    imagen = (
        imagen_de_pagina(diseno.imagen_indice)
        if diseno.imagen_indice
        else BOSQUEJO_ESTANDAR.as_uri()
    )
    return {
        "imagen": imagen,
        "etiquetas": etiquetas,
        "ancho": f"{ancho:.1f}",
        "alto": f"{alto:.1f}",
        "izquierda": f"{izquierda:.1f}",
        # La lista compacta va debajo del bosquejo (que arranca a 46 mm).
        "arriba_lista": f"{46 + alto + 8:.1f}",
    }
