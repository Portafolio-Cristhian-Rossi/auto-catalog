from django.contrib import admin
from django.utils.html import format_html

from .models import AperturaSeccion, DisenoCatalogo, Imagen


def _miniatura(archivo, alto=60):
    if not archivo:
        return "—"
    return format_html('<img src="{}" style="height:{}px;border-radius:3px">', archivo.url, alto)


@admin.register(Imagen)
class ImagenAdmin(admin.ModelAdmin):
    list_display = ["miniatura", "nombre", "subida", "donde_se_usa"]
    list_display_links = ["miniatura", "nombre"]
    search_fields = ["nombre"]
    fields = ["nombre", "imagen", "vista_previa"]
    readonly_fields = ["vista_previa"]

    @admin.display(description="")
    def miniatura(self, obj):
        return _miniatura(obj.imagen, 70)

    @admin.display(description="vista previa")
    def vista_previa(self, obj):
        return _miniatura(obj.imagen, 300)

    @admin.display(description="se usa en")
    def donde_se_usa(self, obj):
        usos = []
        if DisenoCatalogo.objects.filter(portada=obj).exists():
            usos.append("portada por defecto")
        usos += [f"sección {a.sistema}" for a in AperturaSeccion.objects.filter(imagen=obj).select_related("sistema")]
        return ", ".join(usos) or "—"
