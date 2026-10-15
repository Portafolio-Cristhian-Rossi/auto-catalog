"""Catálogos PDF emitidos y la foto de qué productos llevaba cada uno."""

from django.db import models
from django.utils import timezone

from inventario.models import Producto

MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "septiembre", "octubre", "noviembre", "diciembre",
]


class CatalogoGenerado(models.Model):
    class Tipo(models.TextChoices):
        COMPLETO = "completo", "Completo"
        NOVEDADES = "novedades", "Novedades"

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
