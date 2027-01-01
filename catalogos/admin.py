from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseNotAllowed, HttpResponseNotFound, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html, format_html_join
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.safestring import mark_safe

from inventario.models import Sistema

from . import alertas, editor_bosquejo, vista_previa
from .generador import ErrorDeGeneracion, generar
from .models import AperturaSeccion, CatalogoGenerado, DisenoCatalogo, Imagen, ItemCatalogo
from .widgets import SelectorDeImagen


def _miniatura(archivo, alto=60):
    if not archivo:
        return "—"
    return format_html('<img src="{}" style="height:{}px;border-radius:3px">', archivo.url, alto)


def _campo_de_imagen(db_field, kwargs):
    """Las portadas se eligen viendo las miniaturas de la biblioteca."""
    kwargs["widget"] = SelectorDeImagen
    kwargs["empty_label"] = "Sin imagen"
    return kwargs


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


class AperturaSeccionInline(admin.TabularInline):
    model = AperturaSeccion
    classes = ["collapse"]
    fields = ["sistema", "imagen", "vista_previa"]
    readonly_fields = ["vista_previa"]
    extra = 0

    @admin.display(description="")
    def vista_previa(self, obj):
        return _miniatura(obj.imagen.imagen if obj.pk else None, 70)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        campo = super().formfield_for_dbfield(db_field, request, **kwargs)
        # Sin los íconos de editar/ver al lado de cada lista; en la imagen queda el "+"
        # para subir una nueva sin salir de la pantalla. (Los íconos los agrega el admin
        # al final, por eso se ajustan acá y no en formfield_for_foreignkey.)
        if db_field.name in ("sistema", "imagen"):
            widget = campo.widget
            widget.can_change_related = widget.can_view_related = widget.can_delete_related = False
            widget.can_add_related = db_field.name == "imagen"
        return campo

    def get_extra(self, request, obj=None, **kwargs):
        # Una fila vacía por cada sección que todavía no tiene imagen.
        con_imagen = obj.aperturas.count() if obj else 0
        return max(Sistema.objects.count() - con_imagen, 0)

    def get_max_num(self, request, obj=None, **kwargs):
        return Sistema.objects.count()


@admin.register(DisenoCatalogo)
class DisenoCatalogoAdmin(admin.ModelAdmin):
    """Una sola pantalla: logo, portada por defecto e imagen de cada sección."""

    # La clase "ver-…" dice qué página mostrar en la vista previa al tocar ese grupo.
    fieldsets = [
        ("Negocio", {"fields": ["nombre_negocio", "logo", "logo_en_uso", "whatsapp"]}),
        ("Colores", {
            "classes": ["collapse"],
            "fields": [("color_principal", "color_precio"), ("color_fondo", "color_whatsapp")],
        }),
        ("Recuadros de los productos", {
            "classes": ["collapse", "ver-productos"],
            "fields": [("letra", "tamano_letra"), "distribucion", ("borde", "esquinas")],
        }),
        ("Sello de producto nuevo", {
            "classes": ["collapse", "ver-productos"],
            "fields": [("nuevo_texto", "nuevo_color"), ("nuevo_forma", "nuevo_esquina"), "nuevo_imagen"],
        }),
        ("Aviso de sin stock", {
            "classes": ["collapse", "ver-productos"],
            "fields": [
                ("sin_stock_texto", "sin_stock_color"), ("sin_stock_forma", "sin_stock_esquina"),
                "sin_stock_imagen",
            ],
        }),
        ("Portada", {
            "classes": ["collapse", "ver-portada"], "fields": ["portada", "textos_sobre_imagenes"],
        }),
        ("Índice", {"classes": ["collapse", "ver-indice"], "fields": ["bosquejo_del_indice"]}),
    ]
    # Lo que "Volver al aspecto original" repone.
    ASPECTO = [
        "color_principal", "color_precio", "color_fondo", "color_whatsapp", "letra", "tamano_letra",
        "distribucion", "borde", "esquinas", "nuevo_texto", "nuevo_color", "nuevo_forma",
        "nuevo_esquina", "sin_stock_texto", "sin_stock_color", "sin_stock_forma", "sin_stock_esquina",
    ]
    readonly_fields = ["logo_en_uso", "bosquejo_del_indice"]

    def get_urls(self):
        return [
            path(
                "bosquejo/",
                self.admin_site.admin_view(lambda request: editor_bosquejo.editar(self, request)),
                name="catalogos_bosquejo",
            ),
            path(
                "vista-previa/",
                self.admin_site.admin_view(self.vista_previa),
                name="catalogos_vista_previa",
            ),
        ] + super().get_urls()

    def vista_previa(self, request):
        """Una página del catálogo con lo que hay en el formulario, sin guardarlo.

        Lo que esté a medio escribir o mal se ignora: se ve con el valor guardado.
        """
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        diseno = DisenoCatalogo.obtener()
        aperturas = {a.sistema_id: a.imagen for a in diseno.aperturas.select_related("imagen")}
        form = self.get_form(request, diseno, change=True)(request.POST, request.FILES, instance=diseno)
        if not form.is_valid():
            guardado = DisenoCatalogo.obtener()
            for campo in form.errors:
                if campo in form.fields:
                    setattr(diseno, campo, getattr(guardado, campo))
        for formset in self._create_formsets(request, diseno, change=True)[0]:
            if formset.is_valid():
                aperturas = {
                    d["sistema"].pk: d["imagen"]
                    for d in (f.cleaned_data for f in formset.forms)
                    if d.get("sistema") and d.get("imagen") and not d.get("DELETE")
                }
        pagina = request.POST.get("pagina", "")
        if pagina.startswith("seccion-"):
            numero = pagina.removeprefix("seccion-")
            if not numero.isdecimal() or not Sistema.objects.filter(pk=numero).exists():
                return HttpResponseNotFound()
        return HttpResponse(vista_previa.html(diseno, aperturas, pagina))

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        campo = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name in self.ASPECTO:
            campo.widget.attrs["data-original"] = db_field.default
        return campo

    @admin.display(description="bosquejo del índice")
    def bosquejo_del_indice(self, obj):
        estado = "se muestra" if obj.indice_con_bosquejo else "no se muestra"
        return format_html(
            '<a class="button" href="{}">Editar el bosquejo de la bici</a>'
            '<br><span style="color:var(--body-quiet-color)">La bici con las secciones del índice ({}).</span>',
            reverse("admin:catalogos_bosquejo"), estado,
        )
    inlines = [AperturaSeccionInline]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        diseno = DisenoCatalogo.obtener()
        return HttpResponseRedirect(
            reverse("admin:catalogos_disenocatalogo_change", args=[diseno.pk])
        )

    def change_view(self, request, object_id, form_url="", extra_context=None):
        DisenoCatalogo.obtener()  # por si todavía no existe la fila
        extra_context = {
            **(extra_context or {}),
            "title": "Diseño del catálogo",
            "partes": Sistema.objects.all(),
            "show_save_and_continue": False,
            "show_save_and_add_another": False,
        }
        return super().change_view(request, "1", form_url, extra_context)

    def response_change(self, request, obj):
        self.message_user(request, "Diseño guardado. Se usa a partir del próximo catálogo que generes.")
        return HttpResponseRedirect(request.path)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "portada":
            kwargs = _campo_de_imagen(db_field, kwargs)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    @admin.display(description="logo que se está usando")
    def logo_en_uso(self, obj):
        if obj.logo:
            origen = "el logo subido"
            url = obj.logo.url
        elif obj.ruta_logo:
            origen = "el logotipo que está en la carpeta de datos (porque no hay uno subido)"
            url = f"{settings.MEDIA_URL}identidad/{obj.ruta_logo.name}"
        else:
            return f"Ninguno: el catálogo escribe “{obj.nombre_negocio}” en letra común."
        return format_html(
            '<img src="{}" style="height:48px;background:#fff;padding:6px;border:1px solid #ddd">'
            '<br><span style="color:var(--body-quiet-color)">Es {}.</span>',
            url, origen,
        )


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
            return ["tipo", "titulo", "incluir_sin_stock", "portada"]
        return [
            "tipo", "titulo", "incluir_sin_stock", "portada", "generado", "paginas", "descargar",
            "cambios_desde_que_se_emitio",
        ]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "portada":
            kwargs = _campo_de_imagen(db_field, kwargs)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_changeform_initial_data(self, request):
        # La portada viene elegida con la del diseño; se puede cambiar para este catálogo.
        return {"portada": DisenoCatalogo.obtener().portada_id, **super().get_changeform_initial_data(request)}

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
            portada=original.portada,
        )
        try:
            generar(nuevo)
        except ErrorDeGeneracion as e:
            self.message_user(request, f"No se pudo generar el catálogo: {e}", messages.ERROR)
        else:
            self.avisar_generado(request, nuevo)
        volver = request.POST.get("volver", "")
        if not url_has_allowed_host_and_scheme(volver, allowed_hosts={request.get_host()}):
            volver = reverse("panel:catalogos")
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
        extra_context = {
            **(extra_context or {}),
            "title": "Generar catálogo",
            "show_save_and_add_another": False,
            "show_save_and_continue": False,
        }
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
        return HttpResponseRedirect(reverse("panel:catalogos"))

    def save_related(self, request, form, formsets, change):
        if not getattr(form.instance, "error_de_generacion", None):
            super().save_related(request, form, formsets, change)

    def log_addition(self, request, obj, message):
        if not getattr(obj, "error_de_generacion", None):
            super().log_addition(request, obj, message)
