from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseNotAllowed, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html, format_html_join
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.safestring import mark_safe

from . import alertas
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
    list_display = [
        "__str__", "tipo", "generado", "cantidad_productos", "paginas", "descargar", "al_dia",
    ]
    list_filter = ["tipo"]
    inlines = [ItemInline]

    def get_fields(self, request, obj=None):
        if obj is None:
            return ["tipo", "titulo", "incluir_sin_stock"]
        return [
            "tipo", "titulo", "incluir_sin_stock", "generado", "paginas", "descargar",
            "cambios_desde_que_se_emitio",
        ]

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

    @admin.display(description="¿al día?")
    def al_dia(self, obj):
        # Solo importa el último de cada tipo: los anteriores ya no circulan.
        if CatalogoGenerado.objects.filter(tipo=obj.tipo, generado__gt=obj.generado).exists():
            return mark_safe('<span style="color:var(--body-quiet-color)">reemplazado</span>')
        estado = alertas.estado(obj)
        if not estado.desactualizado:
            return mark_safe('<span style="color:#1e8449">✔ al día</span>')
        color = "#c0392b" if estado.graves else "#d68910"
        return format_html(
            '<span style="color:{};white-space:nowrap" title="{}">⚠ desactualizado</span>',
            color, estado.resumen,
        )

    @admin.display(description="cambios desde que se emitió")
    def cambios_desde_que_se_emitio(self, obj):
        estado = alertas.estado(obj)
        if not estado.desactualizado:
            return "Ninguno: el catálogo está al día."
        filas = [(c.item.codigo, c.item.nombre, c.motivo) for c in estado.cambios]
        filas += [(p.codigo, p.nombre, "hoy entraría y no está") for p in estado.faltan]
        lista = format_html_join(
            "", "<li><b>{}</b> · {} — <i>{}</i></li>", filas
        )
        # El botón usa el formulario de la página (que ya trae el token CSRF).
        boton = format_html(
            '<button type="submit" class="button" formaction="{}" formmethod="post" '
            'style="margin-top:8px">Generar uno nuevo con los datos de hoy</button>',
            reverse("admin:catalogos_catalogogenerado_regenerar", args=[obj.pk]),
        )
        return format_html('<ul style="margin:0;padding-left:18px">{}</ul>{}', lista, boton)

    def get_urls(self):
        return [
            path(
                "<int:pk>/regenerar/",
                self.admin_site.admin_view(self.regenerar),
                name="catalogos_catalogogenerado_regenerar",
            ),
        ] + super().get_urls()

    def regenerar(self, request, pk):
        """Genera un catálogo nuevo con la misma configuración que uno ya emitido."""
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not self.has_add_permission(request):
            raise PermissionDenied
        original = get_object_or_404(CatalogoGenerado, pk=pk)
        nuevo = CatalogoGenerado(
            tipo=original.tipo,
            titulo=original.titulo,
            incluir_sin_stock=original.incluir_sin_stock,
        )
        try:
            generar(nuevo)
        except ErrorDeGeneracion as e:
            self.message_user(request, f"No se pudo generar el catálogo: {e}", messages.ERROR)
        else:
            self.avisar_generado(request, nuevo)
        volver = request.POST.get("volver", "")
        if not url_has_allowed_host_and_scheme(volver, allowed_hosts={request.get_host()}):
            volver = reverse("admin:catalogos_catalogogenerado_changelist")
        return HttpResponseRedirect(volver)

    def avisar_generado(self, request, obj):
        self.message_user(
            request,
            format_html(
                'Catálogo "{}" generado: {} productos en {} páginas. '
                '<a href="{}" target="_blank">Abrir PDF</a>',
                obj, obj.items.count(), obj.paginas, obj.archivo.url,
            ),
            messages.SUCCESS,
        )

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
        self.avisar_generado(request, obj)
        return HttpResponseRedirect(reverse("admin:catalogos_catalogogenerado_changelist"))

    def save_related(self, request, form, formsets, change):
        if not getattr(form.instance, "error_de_generacion", None):
            super().save_related(request, form, formsets, change)

    def log_addition(self, request, obj, message):
        if not getattr(obj, "error_de_generacion", None):
            super().log_addition(request, obj, message)
