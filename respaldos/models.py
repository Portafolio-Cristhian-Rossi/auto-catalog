import os
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ConfiguracionRespaldos(models.Model):
    """Configuración de los backups. Hay una sola fila (ver obtener())."""

    carpeta = models.CharField(
        "carpeta de destino",
        max_length=500,
        blank=True,
        help_text=(
            "Dónde se guardan los backups. Conviene una carpeta de OneDrive o Google Drive, "
            "o un disco externo, para que sobrevivan aunque se rompa la PC. "
            "Si se deja vacía, se usa la carpeta backups/ de la aplicación."
        ),
    )

    class Meta:
        verbose_name = "backups"
        verbose_name_plural = "backups"

    def __str__(self):
        return "Backups"

    @classmethod
    def obtener(cls):
        configuracion, _ = cls.objects.get_or_create(pk=1)
        return configuracion

    @property
    def carpeta_destino(self):
        return Path(self.carpeta) if self.carpeta else settings.CARPETA_BACKUPS_POR_DEFECTO

    @property
    def usa_carpeta_por_defecto(self):
        return not self.carpeta

    def clean(self):
        if not self.carpeta:
            return
        carpeta = Path(self.carpeta)
        if not carpeta.is_absolute():
            raise ValidationError({"carpeta": "Tiene que ser una ruta completa, como D:\\Backups."})
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise ValidationError({"carpeta": f"No se pudo crear la carpeta: {e.strerror}."})
        if not os.access(carpeta, os.W_OK):
            raise ValidationError({"carpeta": "No hay permiso para escribir en esa carpeta."})

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
