"""Pantalla del panel para armar el bosquejo del índice arrastrando etiquetas y puntos."""

from django import forms
from django.contrib import messages
from django.db import transaction
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.templatetags.static import static

from inventario.models import FotoProducto, Producto, Sistema

from . import bosquejo, estilo
from .models import BOSQUEJO_ESTANDAR_URL, DisenoCatalogo, Imagen, PuntoBosquejo
from .widgets import SelectorDeImagen

# Dónde aparece una sección recién activada (en % del bosquejo).
POSICION_NUEVA = (50.0, 50.0)


class FormBosquejo(forms.Form):
    indice_con_bosquejo = forms.BooleanField(
        label="Mostrar el bosquejo en el índice", required=False
    )
    imagen_indice = forms.ModelChoiceField(
        Imagen.objects.all(),
        label="Imagen de la bici",
        required=False,
        empty_label="Dibujo estándar",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["imagen_indice"].widget = SelectorDeImagen(
            choices=self.fields["imagen_indice"].choices,
            imagen_por_defecto_url=static(BOSQUEJO_ESTANDAR_URL),
        )


def _porcentaje(valor, por_defecto):
    try:
        return min(100.0, max(0.0, float(valor)))
    except (TypeError, ValueError):
        return por_defecto


def _foto_de(sistema):
    """Foto de un producto de la sección, para la etiqueta (como en el PDF)."""
    foto = (
        FotoProducto.objects.filter(
            producto__tipo_pieza__sistema=sistema, producto__estado=Producto.Estado.ACTIVO
        )
        .order_by("producto__tipo_pieza__orden", "producto__nombre", "orden")
        .first()
    )
    return foto.imagen.url if foto else ""


def editar(model_admin, request):
    diseno = DisenoCatalogo.obtener()
    sistemas = list(Sistema.objects.order_by("orden", "nombre"))
    puntos = {p.sistema_id: p for p in diseno.puntos.all()}

    if request.method == "POST":
        form = FormBosquejo(request.POST)
        if form.is_valid():
            with transaction.atomic():
                diseno.indice_con_bosquejo = form.cleaned_data["indice_con_bosquejo"]
                diseno.imagen_indice = form.cleaned_data["imagen_indice"]
                diseno.save()
                for s in sistemas:
                    if not request.POST.get(f"mostrar_{s.pk}"):
                        PuntoBosquejo.objects.filter(sistema=s).delete()
                        continue
                    previo = puntos.get(s.pk)
                    datos = {
                        "diseno": diseno,
                        "etiqueta_x": _porcentaje(request.POST.get(f"ex_{s.pk}"), previo.etiqueta_x if previo else POSICION_NUEVA[0]),
                        "etiqueta_y": _porcentaje(request.POST.get(f"ey_{s.pk}"), previo.etiqueta_y if previo else POSICION_NUEVA[1]),
                        "parte_x": None,
                        "parte_y": None,
                    }
                    if request.POST.get(f"linea_{s.pk}"):
                        datos["parte_x"] = _porcentaje(request.POST.get(f"px_{s.pk}"), datos["etiqueta_x"])
                        datos["parte_y"] = _porcentaje(request.POST.get(f"py_{s.pk}"), datos["etiqueta_y"])
                    PuntoBosquejo.objects.update_or_create(sistema=s, defaults=datos)
            model_admin.message_user(
                request, "Bosquejo guardado. Se usa a partir del próximo catálogo que generes."
            )
            return HttpResponseRedirect(request.path)
        messages.error(request, "Revisá los datos del formulario.")
    else:
        form = FormBosquejo(
            initial={
                "indice_con_bosquejo": diseno.indice_con_bosquejo,
                "imagen_indice": diseno.imagen_indice_id,
            }
        )

    etiquetas = []
    for numero, s in enumerate(sistemas, 1):
        p = puntos.get(s.pk)
        ex, ey = (p.etiqueta_x, p.etiqueta_y) if p else POSICION_NUEVA
        e = bosquejo.Etiqueta(
            sistema_id=s.pk,
            numero=numero,
            nombre=s.nombre,
            enlace="#",
            foto=_foto_de(s),
            etiqueta_x=ex,
            etiqueta_y=ey,
            parte_x=p.parte_x if p else None,
            parte_y=p.parte_y if p else None,
            # ?parte=: se llega desde "Ubicar en la bici", que la trae ya activada.
            visible=p is not None or request.GET.get("parte") == str(s.pk),
        )
        etiquetas.append(e)

    contexto = {
        **model_admin.admin_site.each_context(request),
        "title": "Bosquejo del índice",
        "opts": model_admin.model._meta,
        "form": form,
        "bosquejo": {"imagen": bosquejo.url_de_imagen(diseno), "etiquetas": etiquetas},
        "variables": estilo.para_plantilla(diseno)["variables"],
        "proporcion": f"{bosquejo.proporcion(diseno):.4f}",
    }
    return TemplateResponse(request, "admin/catalogos/bosquejo.html", contexto)
