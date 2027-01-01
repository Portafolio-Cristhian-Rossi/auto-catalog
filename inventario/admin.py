from itertools import groupby

from django import forms
from django.contrib import admin
from django.contrib.admin.utils import flatten_fieldsets
from django.contrib.auth.models import Group, User
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.html import format_html, format_html_join

from .models import (
    Atributo,
    Etiqueta,
    FotoGrupo,
    FotoProducto,
    GrupoVersiones,
    Marca,
    Producto,
    Sistema,
    TipoPieza,
    ValorAtributo,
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
        return HttpResponseRedirect(f"{reverse('panel:partes')}#parte-{obj.sistema_id}")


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


class FotoInline(admin.TabularInline):
    model = FotoProducto
    extra = 1
    fields = ["vista_previa", "imagen", "orden"]
    readonly_fields = ["vista_previa"]

    @admin.display(description="vista previa")
    def vista_previa(self, obj):
        return _miniatura(obj.imagen, 80)


class ValorAtributoInline(admin.TabularInline):
    model = ValorAtributo
    extra = 0

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        # Solo se ofrecen los atributos del tipo de pieza del producto.
        producto = getattr(request, "_producto_en_edicion", None)
        if db_field.name == "atributo" and producto is not None:
            kwargs["queryset"] = Atributo.objects.filter(tipo_pieza=producto.tipo_pieza)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_extra(self, request, obj=None, **kwargs):
        if obj is None:
            return 0
        return max(obj.tipo_pieza.atributos.count() - obj.valores.count(), 0)


class FotoGrupoInline(FotoInline):
    model = FotoGrupo


class VersionInline(admin.TabularInline):
    """Las versiones del grupo. Para sumar una, en el producto se elige "versión de"."""

    model = Producto
    fk_name = "grupo"
    fields = ["version", "codigo", "nombre", "precio", "en_stock", "estado"]
    extra = 0
    show_change_link = True
    verbose_name = "versión"
    verbose_name_plural = "versiones (para sumar una, en el producto elegí “versión de”)"

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(GrupoVersiones)
class GrupoVersionesAdmin(admin.ModelAdmin):
    list_display = ["foto", "nombre", "cantidad_versiones", "tamano_ficha"]
    list_display_links = ["foto", "nombre"]
    search_fields = ["nombre", "versiones__codigo"]
    fields = ["nombre", "vinetas", "tamano_ficha"]
    inlines = [FotoGrupoInline, VersionInline]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("fotos", "versiones")

    @admin.display(description="")
    def foto(self, obj):
        fotos = list(obj.fotos.all())
        return _miniatura(fotos[0].imagen if fotos else None, 40)

    @admin.display(description="versiones")
    def cantidad_versiones(self, obj):
        return len(obj.versiones.all())


class IteradorPorParte(forms.models.ModelChoiceIterator):
    """Los tipos de pieza agrupados por parte de la bici."""

    def __iter__(self):
        if self.field.empty_label is not None:
            yield ("", self.field.empty_label)
        tipos = self.queryset.select_related("sistema").order_by(
            "sistema__orden", "sistema__nombre", "orden", "nombre"
        )
        for sistema, grupo in groupby(tipos, key=lambda t: t.sistema):
            yield (sistema.nombre, [self.choice(t) for t in grupo])


class CampoTipoPieza(forms.ModelChoiceField):
    iterator = IteradorPorParte

    def label_from_instance(self, obj):
        return obj.nombre


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = [
        "foto",
        "codigo",
        "nombre",
        "tipo_pieza",
        "marca_con_logo",
        "precio",
        "en_stock",
        "alerta",
        "estado",
        "revisar",
    ]
    list_display_links = ["codigo", "nombre"]
    list_editable = ["precio", "en_stock"]
    list_filter = [
        "en_stock",
        "estado",
        "revisar",
        "tipo_pieza__sistema",
        "tipo_pieza",
        "marca",
        "etiquetas",
        ("grupo", admin.EmptyFieldListFilter),
    ]
    search_fields = ["codigo", "nombre", "vinetas", "grupo__nombre"]
    autocomplete_fields = ["marca", "grupo"]
    filter_horizontal = ["etiquetas"]
    list_select_related = ["tipo_pieza__sistema", "marca", "grupo"]
    list_per_page = 50
    inlines = [FotoInline, ValorAtributoInline]
    fieldsets = [
        # El primero está siempre a la vista; los demás, en "Más opciones".
        (None, {"fields": ["nombre", ("codigo", "precio"), ("tipo_pieza", "en_stock"), "vinetas"]}),
        ("Marca y estado", {"fields": ["marca", "estado", "fecha_alta", "etiquetas"]}),
        ("Ficha en el catálogo", {"fields": ["grupo", "version", "tamano_ficha"]}),
        ("Revisión", {"fields": ["revisar", "nota_revision"]}),
    ]
    actions = ["marcar_sin_stock", "marcar_en_stock", "discontinuar", "reactivar", "marcar_revisado"]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("fotos", "grupo__fotos")

    def get_form(self, request, obj=None, **kwargs):
        request._producto_en_edicion = obj
        # El precio se escribe y se muestra con coma.
        return super().get_form(request, obj, **{"localized_fields": ["precio"], **kwargs})

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "tipo_pieza":
            kwargs["form_class"] = CampoTipoPieza
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {"title": "Cambiar varios a la vez"} | (extra_context or {}))

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        campo = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "vinetas":
            campo.label = "Características"
            campo.help_text = "Una por línea."
            campo.widget.attrs["rows"] = 4
        if db_field.name == "tipo_pieza":
            # Solo el "+": editar o borrar tipos se hace desde Configuración.
            campo.widget.can_change_related = campo.widget.can_view_related = False
            campo.widget.can_delete_related = False
        return campo

    def render_change_form(self, request, context, *args, **kwargs):
        context["title"] = context["original"].nombre if context.get("original") else "Agregar producto"
        context["subtitle"] = None
        # Un error escondido en "Más opciones" no se vería: en ese caso va abierta.
        a_la_vista = set(flatten_fieldsets(self.fieldsets[:1]))
        errores = set(context["adminform"].form.errors) - a_la_vista - {"__all__"}
        otros_inlines = context["inline_admin_formsets"][1:]
        context["error_en_mas_opciones"] = bool(errores) or any(
            f.formset.is_bound and not f.formset.is_valid() for f in otros_inlines
        )
        return super().render_change_form(request, context, *args, **kwargs)

    def response_post_save_add(self, request, obj):
        return HttpResponseRedirect(reverse("panel:productos"))

    response_post_save_change = response_post_save_add

    def response_delete(self, request, obj_display, obj_id):
        super().response_delete(request, obj_display, obj_id)  # deja el mensaje
        return HttpResponseRedirect(reverse("panel:productos"))

    @admin.display(description="")
    def foto(self, obj):
        fotos = list(obj.fotos.all())
        if not fotos and obj.grupo:  # una versión muestra la foto de su ficha
            fotos = list(obj.grupo.fotos.all())
        return _miniatura(fotos[0].imagen if fotos else None, 40)

    @admin.display(description="marca", ordering="marca__nombre")
    def marca_con_logo(self, obj):
        if obj.marca is None:
            return "—"
        if obj.marca.logo:
            return format_html(
                '<img src="{}" alt="{}" title="{}" style="height:18px">',
                obj.marca.logo.url, obj.marca.nombre, obj.marca.nombre,
            )
        return obj.marca.nombre

    @admin.display(description="")
    def alerta(self, obj):
        sellos = []
        if obj.sin_stock:
            sellos.append(("#c0392b", "SIN STOCK"))
        if obj.es_nuevo:
            sellos.append(("#1e8449", "NUEVO"))
        return format_html_join(
            " ",
            '<span style="color:#fff;background:{};padding:1px 6px;border-radius:3px;'
            'font-size:11px;white-space:nowrap">{}</span>',
            sellos,
        )

    @admin.action(description="Marcar sin stock")
    def marcar_sin_stock(self, request, queryset):
        n = queryset.update(en_stock=False)
        self.message_user(request, f"{n} productos marcados sin stock.")

    @admin.action(description="Marcar en stock")
    def marcar_en_stock(self, request, queryset):
        n = queryset.update(en_stock=True)
        self.message_user(request, f"{n} productos marcados en stock.")

    @admin.action(description="Discontinuar los productos seleccionados")
    def discontinuar(self, request, queryset):
        n = queryset.update(estado=Producto.Estado.DISCONTINUADO)
        self.message_user(request, f"{n} productos discontinuados.")

    @admin.action(description="Reactivar los productos seleccionados")
    def reactivar(self, request, queryset):
        n = queryset.update(estado=Producto.Estado.ACTIVO)
        self.message_user(request, f"{n} productos reactivados.")

    @admin.action(description="Marcar como revisados")
    def marcar_revisado(self, request, queryset):
        n = queryset.update(revisar=False)
        self.message_user(request, f"{n} productos marcados como revisados.")
