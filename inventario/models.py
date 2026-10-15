"""Inventario: productos organizados por parte de la bici (Sistema → Tipo de pieza)."""

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Sistema(models.Model):
    """Gran parte de la bici; cada sistema es una sección del catálogo (Frenos, Transmisión...)."""

    nombre = models.CharField(max_length=80, unique=True)
    orden = models.PositiveSmallIntegerField(
        default=0, help_text="Posición de la sección en el catálogo."
    )
    descripcion = models.TextField(blank=True)
    imagen_portada = models.ImageField(
        upload_to="sistemas/",
        blank=True,
        help_text="Foto grande para la página de apertura de la sección.",
    )

    class Meta:
        ordering = ["orden", "nombre"]
        verbose_name_plural = "sistemas"

    def __str__(self):
        return self.nombre


class TipoPieza(models.Model):
    """Tipo de pieza dentro de un sistema (V-Brake, cambio, puños...)."""

    sistema = models.ForeignKey(Sistema, on_delete=models.PROTECT, related_name="tipos")
    nombre = models.CharField(max_length=80)
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sistema__orden", "orden", "nombre"]
        constraints = [
            models.UniqueConstraint(fields=["sistema", "nombre"], name="tipo_unico_por_sistema")
        ]
        verbose_name = "tipo de pieza"
        verbose_name_plural = "tipos de pieza"

    def __str__(self):
        return f"{self.sistema} › {self.nombre}"


class Atributo(models.Model):
    """Atributo filtrable que aplica a un tipo de pieza (diámetro, velocidades, rodado...)."""

    tipo_pieza = models.ForeignKey(TipoPieza, on_delete=models.CASCADE, related_name="atributos")
    nombre = models.CharField(max_length=60)
    unidad = models.CharField(max_length=20, blank=True, help_text='Por ejemplo "mm" o "vel."')
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["tipo_pieza", "orden", "nombre"]
        constraints = [
            models.UniqueConstraint(fields=["tipo_pieza", "nombre"], name="atributo_unico_por_tipo")
        ]

    def __str__(self):
        return f"{self.nombre} ({self.unidad})" if self.unidad else self.nombre


class Marca(models.Model):
    nombre = models.CharField(max_length=60, unique=True)
    logo = models.ImageField(upload_to="marcas/", blank=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Etiqueta(models.Model):
    """Etiqueta secundaria: permite que un producto aparezca en otro contexto sin duplicarlo."""

    nombre = models.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class ProductoQuerySet(models.QuerySet):
    def activos(self):
        return self.filter(estado=Producto.Estado.ACTIVO)

    def sin_stock(self):
        return self.activos().filter(stock_actual=0)

    def bajo_minimo(self):
        """Con stock pero por debajo (o igual) del mínimo."""
        return self.activos().filter(stock_actual__gt=0, stock_actual__lte=models.F("stock_minimo"))

    def nuevos(self):
        desde = timezone.localdate() - timedelta(days=settings.DIAS_PRODUCTO_NUEVO)
        return self.activos().filter(fecha_alta__gte=desde)


class Producto(models.Model):
    class Estado(models.TextChoices):
        ACTIVO = "activo", "Activo"
        DISCONTINUADO = "discontinuado", "Discontinuado"

    codigo = models.CharField("código", max_length=30, unique=True)
    nombre = models.CharField(max_length=150)
    marca = models.ForeignKey(Marca, on_delete=models.PROTECT, null=True, blank=True)
    tipo_pieza = models.ForeignKey(
        TipoPieza, on_delete=models.PROTECT, related_name="productos", verbose_name="tipo de pieza"
    )
    vinetas = models.TextField(
        "viñetas", blank=True, help_text="Una característica por línea; cada línea es una viñeta."
    )
    precio = models.DecimalField(
        "precio (US$ con IVA)", max_digits=10, decimal_places=2, null=True, blank=True
    )
    fecha_alta = models.DateField(
        default=timezone.localdate,
        help_text="Durante los primeros días desde esta fecha lleva el sello NUEVO.",
    )
    estado = models.CharField(max_length=15, choices=Estado, default=Estado.ACTIVO)
    stock_actual = models.PositiveIntegerField(default=0)
    stock_minimo = models.PositiveIntegerField(
        "stock mínimo", default=0, help_text="Por debajo de este número aparece una alerta."
    )
    etiquetas = models.ManyToManyField(Etiqueta, blank=True)
    revisar = models.BooleanField(
        default=False, help_text="Marcado para revisión (por ejemplo, duplicado al importar)."
    )
    nota_revision = models.TextField("nota de revisión", blank=True)
    creado = models.DateTimeField(auto_now_add=True)
    modificado = models.DateTimeField(auto_now=True)

    objects = ProductoQuerySet.as_manager()

    class Meta:
        ordering = ["tipo_pieza", "nombre"]

    def __str__(self):
        return f"{self.codigo} · {self.nombre}"

    @property
    def lista_vinetas(self):
        return [linea.strip() for linea in self.vinetas.splitlines() if linea.strip()]

    @property
    def es_nuevo(self):
        return (timezone.localdate() - self.fecha_alta).days <= settings.DIAS_PRODUCTO_NUEVO

    @property
    def sin_stock(self):
        return self.stock_actual == 0

    @property
    def bajo_minimo(self):
        return 0 < self.stock_actual <= self.stock_minimo

    @property
    def foto_principal(self):
        return self.fotos.first()


class FotoProducto(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="fotos")
    imagen = models.ImageField(upload_to="productos/")
    orden = models.PositiveSmallIntegerField(default=0, help_text="La primera es la principal.")

    class Meta:
        ordering = ["orden", "id"]
        verbose_name = "foto"
        verbose_name_plural = "fotos"

    def __str__(self):
        return f"Foto de {self.producto.codigo}"


class ValorAtributo(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="valores")
    atributo = models.ForeignKey(Atributo, on_delete=models.PROTECT)
    valor = models.CharField(max_length=60)

    class Meta:
        ordering = ["atributo__orden"]
        constraints = [
            models.UniqueConstraint(fields=["producto", "atributo"], name="valor_unico_por_atributo")
        ]
        verbose_name = "valor de atributo"
        verbose_name_plural = "atributos"

    def __str__(self):
        return f"{self.atributo.nombre}: {self.valor}"

    def clean(self):
        # Si falta alguno de los dos, ya lo reporta la validación del campo.
        producto = getattr(self, "producto", None)
        if not self.atributo_id or producto is None:
            return
        if self.atributo.tipo_pieza_id != producto.tipo_pieza_id:
            raise ValidationError(
                {"atributo": f'"{self.atributo}" no corresponde a {self.producto.tipo_pieza}.'}
            )
