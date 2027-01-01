"""Catálogos PDF emitidos, la foto de qué productos llevaba cada uno y su diseño."""

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, RegexValidator
from django.db import models
from django.templatetags.static import static
from django.utils import timezone

from inventario.models import Producto, Sistema

from . import whatsapp

# Un logotipo dejado a mano en data/media/ (por ejemplo, sacado de un catálogo anterior).
# Se usa cuando no se subió un logo.
LOGOTIPO_LOCAL = "identidad/logotipo_*.svg"

# Los dibujos de la bici que vienen con el programa (son nuestros: se versionan).
CARPETA_BICIS = Path(__file__).parent / "static" / "catalogos" / "bicis"
CARPETA_BICIS_URL = "catalogos/bicis/"  # para static()


class Imagen(models.Model):
    """Biblioteca de imágenes para portadas y aperturas de sección: se suben de antemano
    y después se eligen."""

    nombre = models.CharField(max_length=80)
    imagen = models.ImageField(
        upload_to="imagenes_catalogo/",
        help_text="Vertical (proporción A4, por ejemplo 2480 × 3508 px) para que llene la página sin recortes.",
    )
    subida = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "imagen para el catálogo"
        verbose_name_plural = "imágenes para el catálogo"

    def __str__(self):
        return self.nombre


class CampoColor(models.CharField):
    """Un color como lo entrega el selector del navegador: #rrggbb."""

    def __init__(self, *args, **kwargs):
        kwargs["max_length"] = 7
        kwargs["validators"] = [RegexValidator(r"^#[0-9a-fA-F]{6}\Z", "Elegí un color.")]
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        nombre, ruta, args, kwargs = super().deconstruct()
        del kwargs["max_length"], kwargs["validators"]
        return nombre, ruta, args, kwargs

    def formfield(self, **kwargs):
        return super().formfield(**{**kwargs, "widget": forms.ColorInput})


class Letra(models.TextChoices):
    SEGOE = "segoe", "Segoe UI"
    ARIAL = "arial", "Arial"
    VERDANA = "verdana", "Verdana"
    TREBUCHET = "trebuchet", "Trebuchet"
    BAHNSCHRIFT = "bahnschrift", "Bahnschrift"
    GEORGIA = "georgia", "Georgia"


class TamanoLetra(models.TextChoices):
    CHICA = "chica", "Chica"
    NORMAL = "normal", "Normal"
    GRANDE = "grande", "Grande"


class Distribucion(models.TextChoices):
    IZQUIERDA = "izquierda", "Foto a la izquierda"
    DERECHA = "derecha", "Foto a la derecha"
    ARRIBA = "arriba", "Foto arriba"


class Borde(models.TextChoices):
    SIN = "sin", "Sin borde"
    FINO = "fino", "Gris fino"
    COLOR = "color", "Del color principal"


class Esquinas(models.TextChoices):
    RECTAS = "rectas", "Rectas"
    SUAVES = "suaves", "Suaves"
    REDONDAS = "redondas", "Redondas"


class FormaNuevo(models.TextChoices):
    ETIQUETA = "etiqueta", "Etiqueta"
    PASTILLA = "pastilla", "Pastilla"
    CIRCULO = "circulo", "Círculo"
    CINTA = "cinta", "Cinta"


class FormaSinStock(models.TextChoices):
    DIAGONAL = "diagonal", "Franja inclinada"
    RECTA = "recta", "Franja recta"
    ETIQUETA = "etiqueta", "Etiqueta"


class Esquina(models.TextChoices):
    """Una esquina de la foto."""

    ARRIBA_IZQUIERDA = "ai", "Arriba a la izquierda"
    ARRIBA_DERECHA = "ad", "Arriba a la derecha"
    ABAJO_IZQUIERDA = "bi", "Abajo a la izquierda"
    ABAJO_DERECHA = "bd", "Abajo a la derecha"


class Dibujo(models.Model):
    """Un dibujo o una foto de la bici para el índice. Cada uno tiene sus propios recuadros."""

    nombre = models.CharField(max_length=80)
    incluido = models.CharField(
        max_length=20, blank=True, help_text="Archivo en CARPETA_BICIS; vacío si se subió."
    )
    archivo = models.FileField(upload_to="dibujos/", blank=True)
    proporcion = models.FloatField("ancho / alto", default=1000 / 760)
    usado = models.BooleanField(
        default=False, help_text="Ya se eligió alguna vez: sus recuadros son los propios."
    )
    # Borrar es esconderlo: así se puede deshacer y reponer.
    borrado = models.BooleanField(default=False)

    class Meta:
        ordering = ["pk"]
        verbose_name = "dibujo de la bici"
        verbose_name_plural = "dibujos de la bici"

    def __str__(self):
        return self.nombre

    @property
    def ruta(self):
        return CARPETA_BICIS / f"{self.incluido}.svg" if self.incluido else Path(self.archivo.path)

    @property
    def url(self):
        return static(f"{CARPETA_BICIS_URL}{self.incluido}.svg") if self.incluido else self.archivo.url


class DisenoCatalogo(models.Model):
    """Identidad del catálogo. Hay una sola fila (ver obtener())."""

    nombre_negocio = models.CharField(
        "nombre del negocio",
        max_length=60,
        default="Mi bicicletería",
        help_text="Aparece en el menú y, si no hay logo, en el catálogo.",
    )
    logo = models.FileField(
        upload_to="identidad/",
        blank=True,
        validators=[FileExtensionValidator(["png", "jpg", "jpeg", "webp", "svg"])],
        help_text=(
            "Logo del negocio (PNG con fondo transparente o SVG). Si no hay, se escribe "
            "el nombre."
        ),
    )
    whatsapp = models.CharField(
        "WhatsApp para pedidos",
        max_length=30,
        blank=True,
        help_text=(
            "Con código de país, por ejemplo +598 99 123 456. Agrega a cada producto un botón "
            "que abre WhatsApp con el pedido escrito. Vacío, el catálogo sale sin botones."
        ),
    )
    portada = models.ForeignKey(
        Imagen,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="portada por defecto",
        help_text="La que viene elegida al generar un catálogo. Sin imagen, la portada se arma con fotos de productos.",
    )
    indice_con_bosquejo = models.BooleanField(
        "índice con el bosquejo de la bici",
        default=True,
        help_text="El índice muestra la bici con una etiqueta por sección que lleva a su capítulo.",
    )
    # El que está en uso. obtener() se ocupa de que siempre haya uno.
    dibujo = models.ForeignKey(
        Dibujo, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
        verbose_name="dibujo de la bici",
    )
    textos_sobre_imagenes = models.BooleanField(
        "escribir el título sobre las imágenes",
        default=True,
        help_text=(
            "En la portada y en las aperturas de sección con imagen, agrega una franja con "
            "el logo y el título. Desmarcalo si las imágenes ya traen sus propios textos."
        ),
    )

    # --- Aspecto (ver estilo.py). Los valores por defecto son el catálogo de siempre. ---
    color_principal = CampoColor(default="#d62828", help_text="Títulos de sección, líneas y detalles.")
    color_precio = CampoColor("color del precio", default="#bfe6fa")
    color_fondo = CampoColor("fondo de las páginas", default="#ffffff")
    color_whatsapp = CampoColor("color del botón de WhatsApp", default="#0b7a5b")
    letra = models.CharField("tipo de letra", max_length=12, choices=Letra, default=Letra.SEGOE)
    tamano_letra = models.CharField(
        "tamaño de la letra", max_length=8, choices=TamanoLetra, default=TamanoLetra.NORMAL,
        help_text="El de los textos de cada producto.",
    )
    distribucion = models.CharField(
        "distribución", max_length=10, choices=Distribucion, default=Distribucion.IZQUIERDA
    )
    borde = models.CharField(max_length=5, choices=Borde, default=Borde.FINO)
    esquinas = models.CharField(max_length=8, choices=Esquinas, default=Esquinas.SUAVES)

    nuevo_texto = models.CharField("texto", max_length=14, default="NUEVO")
    nuevo_color = CampoColor("color", default="#d62828")
    nuevo_forma = models.CharField("forma", max_length=8, choices=FormaNuevo, default=FormaNuevo.ETIQUETA)
    nuevo_esquina = models.CharField("lugar", max_length=2, choices=Esquina, default=Esquina.ARRIBA_IZQUIERDA)
    nuevo_imagen = models.ImageField(
        "imagen propia", upload_to="identidad/", blank=True,
        help_text="Si subís una (mejor PNG con fondo transparente), va en lugar del texto.",
    )
    sin_stock_texto = models.CharField("texto", max_length=20, default="SIN STOCK")
    sin_stock_color = CampoColor("color", default="#1d1d1d")
    sin_stock_forma = models.CharField(
        "forma", max_length=8, choices=FormaSinStock, default=FormaSinStock.DIAGONAL
    )
    sin_stock_esquina = models.CharField(
        "lugar", max_length=2, choices=Esquina, default=Esquina.ABAJO_IZQUIERDA,
        help_text="Para la etiqueta o la imagen propia; las franjas cruzan toda la ficha.",
    )
    sin_stock_imagen = models.ImageField(
        "imagen propia", upload_to="identidad/", blank=True,
        help_text="Si subís una (mejor PNG con fondo transparente), va en lugar del texto.",
    )

    class Meta:
        verbose_name = "diseño del catálogo"
        verbose_name_plural = "diseño del catálogo"

    def __str__(self):
        return "Diseño del catálogo"

    def clean(self):
        try:
            self.whatsapp = whatsapp.limpiar_numero(self.whatsapp)
        except ValidationError as e:
            raise ValidationError({"whatsapp": e.messages}) from e

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def obtener(cls):
        diseno, _ = cls.objects.select_related("dibujo").get_or_create(pk=1)
        if diseno.dibujo is None:
            diseno.dibujo = Dibujo.objects.filter(incluido="clasica").first() or Dibujo.objects.create(
                nombre="Clásica", incluido="clasica"
            )
            diseno.save(update_fields=["dibujo"])
        return diseno

    @property
    def ruta_logo(self):
        """El logo subido; si no hay, el logotipo local; si tampoco, None."""
        if self.logo and Path(self.logo.path).exists():
            return Path(self.logo.path)
        return next(iter(sorted(Path(settings.MEDIA_ROOT).glob(LOGOTIPO_LOCAL))), None)


class PuntoBosquejo(models.Model):
    """Dónde va el recuadro de cada sección en un dibujo de la bici.

    Las posiciones son porcentajes del ancho y del alto de la imagen, así el bosquejo
    sale igual en el editor y en el PDF. La etiqueta es un link al capítulo; si la
    sección corresponde a una parte de la bici, una línea une la etiqueta con esa parte.
    """

    dibujo = models.ForeignKey(Dibujo, on_delete=models.CASCADE, related_name="puntos")
    sistema = models.ForeignKey(Sistema, on_delete=models.CASCADE, related_name="puntos")
    etiqueta_x = models.FloatField(default=50)
    etiqueta_y = models.FloatField(default=50)
    # Sin parte (por ejemplo "Taller"), la etiqueta va sola, sin línea.
    parte_x = models.FloatField(null=True, blank=True)
    parte_y = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["sistema__orden"]
        constraints = [
            models.UniqueConstraint(fields=["dibujo", "sistema"], name="un_recuadro_por_dibujo")
        ]
        verbose_name = "punto del bosquejo"
        verbose_name_plural = "puntos del bosquejo"

    def __str__(self):
        return str(self.sistema)

    @property
    def tiene_parte(self):
        return self.parte_x is not None and self.parte_y is not None


class AperturaSeccion(models.Model):
    """Imagen de la página de apertura de una sección (un sistema)."""

    diseno = models.ForeignKey(DisenoCatalogo, on_delete=models.CASCADE, related_name="aperturas")
    sistema = models.OneToOneField(Sistema, on_delete=models.CASCADE, related_name="apertura")
    imagen = models.ForeignKey(Imagen, on_delete=models.CASCADE, related_name="+")

    class Meta:
        ordering = ["sistema__orden"]
        verbose_name = "imagen de sección"
        verbose_name_plural = "imágenes de las secciones"

    def __str__(self):
        return f"{self.sistema} → {self.imagen}"

MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "septiembre", "octubre", "noviembre", "diciembre",
]


class CatalogoGenerado(models.Model):
    class Tipo(models.TextChoices):
        COMPLETO = "completo", "Completo"
        NOVEDADES = "novedades", "Novedades"
        SELECCION = "seleccion", "Una parte del inventario"

    tipo = models.CharField(max_length=10, choices=Tipo, default=Tipo.COMPLETO)
    titulo = models.CharField(
        "título",
        max_length=120,
        blank=True,
        help_text='Si se deja vacío: "Catálogo 2026" o "Novedades octubre 2026".',
    )
    incluir_sin_stock = models.BooleanField(
        "incluir los productos sin stock",
        default=False,
        help_text="Si se marca, aparecen con una banda SIN STOCK; si no, quedan afuera.",
    )
    generado = models.DateTimeField(default=timezone.now)
    archivo = models.FileField(upload_to="catalogos/", blank=True)
    paginas = models.PositiveSmallIntegerField("páginas", default=0)
    portada = models.ForeignKey(
        Imagen,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="imagen de portada",
        help_text="Sin imagen, la portada se arma con fotos de productos.",
    )
    # Con qué se hizo. Los anteriores a la versión 1.2 no lo tienen: ver con_opciones.
    opciones = models.JSONField(default=dict, blank=True)
    # Ver disenos.py. Vacío en los anteriores a la versión 1.2.
    diseno = models.JSONField("diseño", null=True, blank=True)

    class Meta:
        ordering = ["-generado"]
        verbose_name = "catálogo"
        verbose_name_plural = "catálogos"

    def __str__(self):
        return self.titulo or self.titulo_por_defecto()

    def titulo_por_defecto(self):
        fecha = timezone.localtime(self.generado)
        if self.tipo == self.Tipo.NOVEDADES:
            return f"Novedades {MESES[fecha.month - 1]} {fecha.year}"
        return f"Catálogo {fecha.year}"

    @property
    def con_opciones(self):
        """Todas las opciones, con lo de siempre en las que no se eligieron."""
        # Las novedades suelen ser pocas: van sin índice ni aperturas, todo seguido.
        largo = self.tipo != self.Tipo.NOVEDADES
        return {
            "dias": settings.DIAS_PRODUCTO_NUEVO,  # de las novedades
            "partes": [],  # de la selección: ids de Sistema
            "marca": None,  # de la selección
            "sacados": [],  # ids de Producto
            "precios": "con",  # "con", "sin" o "ajuste"
            "ajuste": 0,  # porcentaje
            "portada": True,
            "indice": largo,
            "aperturas": largo,
        } | self.opciones

    def precio_publicado(self, precio):
        """El precio con el que sale un producto en este catálogo; None si no se muestra."""
        opciones = self.con_opciones
        if precio is None or opciones["precios"] == "sin":
            return None
        if opciones["precios"] == "ajuste":
            precio = precio * (100 + opciones["ajuste"]) / 100
        return Decimal(precio).quantize(Decimal("0.01"), ROUND_HALF_UP)


class ItemCatalogo(models.Model):
    """Un producto tal como salió en un catálogo (precio y stock de ese momento)."""

    catalogo = models.ForeignKey(CatalogoGenerado, on_delete=models.CASCADE, related_name="items")
    # Si el producto se borra, el registro de lo que se emitió se conserva.
    producto = models.ForeignKey(Producto, on_delete=models.SET_NULL, null=True)
    codigo = models.CharField("código", max_length=30)
    nombre = models.CharField(max_length=150)
    precio = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    en_stock = models.BooleanField()
    pagina = models.PositiveSmallIntegerField("página")

    class Meta:
        ordering = ["pagina", "id"]
        verbose_name = "producto incluido"
        verbose_name_plural = "productos incluidos"

    def __str__(self):
        return f"{self.codigo} · {self.nombre}"
