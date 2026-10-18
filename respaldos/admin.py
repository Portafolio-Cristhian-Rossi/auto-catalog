import sys
from pathlib import Path

from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponseNotAllowed, HttpResponseRedirect
from django.urls import path, reverse

from . import respaldo
from .models import ConfiguracionRespaldos


def python_de_la_app():
    """El Python con el que corre la app, relativo a su carpeta: python\\python.exe si se
    instaló con el instalador, .venv\\Scripts\\python.exe en la PC de desarrollo."""
    ejecutable = Path(sys.executable)
    try:
        return str(ejecutable.relative_to(settings.BASE_DIR))
    except ValueError:
        return str(ejecutable)


@admin.register(ConfiguracionRespaldos)
class ConfiguracionRespaldosAdmin(admin.ModelAdmin):
    """Una sola pantalla: la carpeta de destino y la lista de backups."""

    change_form_template = "admin/respaldos/configuracionrespaldos/change_form.html"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        configuracion = ConfiguracionRespaldos.obtener()
        return HttpResponseRedirect(
            reverse("admin:respaldos_configuracionrespaldos_change", args=[configuracion.pk])
        )

    def change_view(self, request, object_id, form_url="", extra_context=None):
        ConfiguracionRespaldos.obtener()  # por si todavía no existe la fila
        configuracion = ConfiguracionRespaldos.objects.get(pk=1)
        extra_context = {
            **(extra_context or {}),
            "title": "Backups",
            "backups": respaldo.listar(),
            "carpeta_destino": configuracion.carpeta_destino,
            "usa_carpeta_por_defecto": configuracion.usa_carpeta_por_defecto,
            "python_de_la_app": python_de_la_app(),
            "show_save_and_continue": False,
            "show_save_and_add_another": False,
        }
        return super().change_view(request, "1", form_url, extra_context)

    def response_change(self, request, obj):
        self.message_user(request, f"Los backups se van a guardar en {obj.carpeta_destino}.")
        return HttpResponseRedirect(request.path)

    def get_urls(self):
        return [
            path(
                "hacer/",
                self.admin_site.admin_view(self.hacer_ahora),
                name="respaldos_hacer",
            ),
            path(
                "descargar/<str:nombre>/",
                self.admin_site.admin_view(self.descargar),
                name="respaldos_descargar",
            ),
        ] + super().get_urls()

    def hacer_ahora(self, request):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not self.has_change_permission(request):
            raise PermissionDenied
        try:
            backup = respaldo.hacer_backup("manual")
        except respaldo.ErrorDeRespaldo as e:
            self.message_user(request, str(e), messages.ERROR)
        else:
            self.message_user(
                request, f"Backup creado: {backup.ruta.name} ({backup.tamano_mb:.1f} MB)."
            )
        return HttpResponseRedirect(reverse("admin:respaldos_configuracionrespaldos_changelist"))

    def descargar(self, request, nombre):
        if not self.has_view_permission(request):
            raise PermissionDenied
        # Solo archivos de la lista (nada de rutas armadas con "..").
        backup = next((b for b in respaldo.listar() if b.ruta.name == nombre), None)
        if backup is None:
            raise Http404
        return FileResponse(open(backup.ruta, "rb"), as_attachment=True, filename=nombre)
