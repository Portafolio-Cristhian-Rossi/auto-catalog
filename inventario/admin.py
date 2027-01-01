from django.contrib import admin
from django.contrib.auth.models import Group, User
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.html import format_html

from .models import (
    Atributo,
    Etiqueta,
    Marca,
    Producto,
    Sistema,
    TipoPieza,
)

admin.site.site_header = "AutoCatalog"
admin.site.site_title = "AutoCatalog"
admin.site.index_title = "Panel"
admin.site.enable_nav_sidebar = False  # el menú es el del panel

# No hay login: no hay usuarios para administrar.
admin.site.unregister(User)
admin.site.unregister(Group)


def _miniatura(imagen, alto=60):
    if not imagen:
        return "—"
    return format_html('<img src="{}" style="height:{}px">', imagen.url, alto)


class TipoPiezaInline(admin.TabularInline):
    model = TipoPieza
    extra = 0


@admin.register(Sistema)
class SistemaAdmin(admin.ModelAdmin):
    list_display = ["nombre", "orden", "cantidad_productos"]
    list_editable = ["orden"]
    inlines = [TipoPiezaInline]

    @admin.display(description="productos")
    def cantidad_productos(self, obj):
        return Producto.objects.filter(tipo_pieza__sistema=obj).count()


class AtributoInline(admin.TabularInline):
    model = Atributo
    extra = 0


@admin.register(TipoPieza)
class TipoPiezaAdmin(admin.ModelAdmin):
    list_display = ["nombre", "sistema", "orden"]
    list_filter = ["sistema"]
    list_editable = ["orden"]
    search_fields = ["nombre", "sistema__nombre"]
    inlines = [AtributoInline]

    def response_post_save_change(self, request, obj):
        return HttpResponseRedirect(f"{reverse('panel:estructura_partes')}?parte={obj.sistema_id}")


@admin.register(Marca)
class MarcaAdmin(admin.ModelAdmin):
    list_display = ["nombre", "logo_chico"]
    search_fields = ["nombre"]

    @admin.display(description="logo")
    def logo_chico(self, obj):
        return _miniatura(obj.logo, 30)


@admin.register(Etiqueta)
class EtiquetaAdmin(admin.ModelAdmin):
    search_fields = ["nombre"]
