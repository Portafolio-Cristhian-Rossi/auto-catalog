from django.contrib import admin, messages
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.html import format_html

from .generador import ErrorDeGeneracion, generar
from .models import CatalogoGenerado, ItemCatalogo


class ItemInline(admin.TabularInline):
    model = ItemCatalogo
    fields = ["pagina", "codigo", "nombre", "precio", "en_stock"]
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(CatalogoGenerado)
class CatalogoGeneradoAdmin(admin.ModelAdmin):
    list_display = ["__str__", "tipo", "generado", "cantidad_productos", "paginas", "descargar"]
    list_filter = ["tipo"]
    inlines = [ItemInline]

    def get_fields(self, request, obj=None):
        if obj is None:
            return ["tipo", "titulo", "incluir_sin_stock"]
        return ["tipo", "titulo", "incluir_sin_stock", "generado", "paginas", "descargar"]

    def get_readonly_fields(self, request, obj=None):
        # Un catálogo emitido no se edita: si algo cambió, se genera uno nuevo.
        return [] if obj is None else self.get_fields(request, obj)

    def get_inlines(self, request, obj):
        return self.inlines if obj else []

    def has_change_permission(self, request, obj=None):
        return False  # se puede ver, no editar

    @admin.display(description="productos")
    def cantidad_productos(self, obj):
        return obj.items.count()

    @admin.display(description="PDF")
    def descargar(self, obj):
        if not obj.archivo:
            return "—"
        return format_html('<a href="{}" target="_blank">Abrir PDF</a>', obj.archivo.url)

    def add_view(self, request, form_url="", extra_context=None):
        extra_context = {**(extra_context or {}), "title": "Generar catálogo"}
        return super().add_view(request, form_url, extra_context)

    def save_model(self, request, obj, form, change):
        try:
            generar(obj)
        except ErrorDeGeneracion as e:
            obj.error_de_generacion = str(e)

    def response_add(self, request, obj, post_url_continue=None):
        error = getattr(obj, "error_de_generacion", None)
        if error:
            # Nada se guardó: se vuelve al formulario con el motivo.
            self.message_user(request, f"No se pudo generar el catálogo: {error}", messages.ERROR)
            return HttpResponseRedirect(request.path)
        self.message_user(
            request,
            format_html(
                'Catálogo "{}" generado: {} productos en {} páginas. <a href="{}" target="_blank">Abrir PDF</a>',
                obj, obj.items.count(), obj.paginas, obj.archivo.url,
            ),
            messages.SUCCESS,
        )
        return HttpResponseRedirect(reverse("admin:catalogos_catalogogenerado_changelist"))

    def save_related(self, request, form, formsets, change):
        if not getattr(form.instance, "error_de_generacion", None):
            super().save_related(request, form, formsets, change)

    def log_addition(self, request, obj, message):
        if not getattr(obj, "error_de_generacion", None):
            super().log_addition(request, obj, message)
