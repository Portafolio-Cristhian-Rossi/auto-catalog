"""Las pantallas propias, salvo Estructura e Inventario, que tienen su módulo."""

import uuid
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from catalogos import alertas
from catalogos.models import CatalogoGenerado, DisenoCatalogo
from escritorio import actualizador, pendientes, ventana
from inventario.models import Producto, Sistema
from respaldos import respaldo
from respaldos.models import ConfiguracionRespaldos

from .productos import para_completar

SIN_STOCK = Q(tipos__productos__estado=Producto.Estado.ACTIVO, tipos__productos__en_stock=False)


def marca_bienvenida():
    """Existe si ya se eligió empezar sin cargar datos."""
    return Path(settings.DATA_DIR) / "bienvenida.ok"


# --- Inicio ---------------------------------------------------------------------------


@require_GET
def inicio(request):
    if not marca_bienvenida().exists() and not Producto.objects.exists():
        return redirect("panel:bienvenida")

    diseno = DisenoCatalogo.obtener()
    puntos = {p.sistema_id: p for p in diseno.dibujo.puntos.all()}
    partes = list(Sistema.objects.annotate(sin_stock=Count("tipos__productos", filter=SIN_STOCK)))
    for parte in partes:
        parte.punto = puntos.get(parte.pk)
    sin_stock = Producto.objects.sin_stock().order_by("nombre")
    return render(request, "panel/inicio.html", {
        "partes": partes,
        "bici": diseno.dibujo.url,
        "proporcion": f"{diseno.dibujo.proporcion:.4f}",
        "catalogos": [alertas.estado(c) for c in alertas.catalogos_vigentes()],
        "sin_stock": sin_stock[:4],
        "total_sin_stock": sin_stock.count(),
        "para_completar": para_completar(),
        **alertas.estado_backups(),
    })


@require_GET
def bienvenida(request):
    return render(request, "panel/bienvenida.html")


@require_POST
def empezar_vacio(request):
    marca_bienvenida().touch()
    return redirect("panel:inicio")


# --- Catálogos ------------------------------------------------------------------------


@require_GET
def catalogos(request):
    vigentes = {c.pk: alertas.estado(c) for c in alertas.catalogos_vigentes()}
    lista = list(CatalogoGenerado.objects.annotate(cantidad=Count("items")).order_by("-generado"))
    for c in lista:
        c.situacion = vigentes.get(c.pk)  # None: lo reemplazó uno más nuevo
    return render(request, "panel/catalogos.html", {"catalogos": lista})


# --- Backups --------------------------------------------------------------------------


@require_GET
def backups(request):
    configuracion = ConfiguracionRespaldos.obtener()
    try:
        lista = respaldo.listar()
    except OSError:
        lista = []
    return render(request, "panel/backups.html", {
        "backups": lista, "configuracion": configuracion, **alertas.estado_backups(),
    })


@require_POST
def hacer_backup(request):
    try:
        backup = respaldo.hacer_backup("manual")
    except respaldo.ErrorDeRespaldo as e:
        messages.error(request, str(e))
    else:
        messages.success(request, f"Backup hecho ({backup.tamano_mb:.1f} MB).")
    return redirect("panel:backups")


@require_POST
def carpeta_backups(request):
    configuracion = ConfiguracionRespaldos.obtener()
    configuracion.carpeta = request.POST.get("carpeta", "").strip()
    try:
        configuracion.full_clean()
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    else:
        configuracion.save()
        messages.success(request, f"Los backups se van a guardar en {configuracion.carpeta_destino}.")
    return redirect("panel:backups")


@require_POST
def elegir_carpeta(request):
    """Abre el cuadro de Windows para elegir una carpeta. Vacío si se cancela."""
    return JsonResponse({"carpeta": ventana.elegir_carpeta()})


def _backup_de_la_lista(nombre):
    # Solo archivos de la lista (nada de rutas armadas con "..").
    backup = next((b for b in respaldo.listar() if b.ruta.name == nombre), None)
    if backup is None:
        raise Http404
    return backup


def _reiniciar_para_restaurar(request, volver):
    if ventana.pedir_reinicio():
        return render(request, "panel/reiniciando.html", {"que": "Cargando los datos"})
    messages.warning(request, "Cerrá la aplicación y volvé a abrirla para terminar de cargar los datos.")
    return redirect(volver)


@require_POST
def restaurar(request, nombre):
    backup = _backup_de_la_lista(nombre)
    try:
        respaldo.validar_zip(backup.ruta)
    except respaldo.ErrorDeRespaldo as e:
        messages.error(request, str(e))
        return redirect("panel:backups")
    pendientes.anotar_restauracion(backup.ruta)
    return _reiniciar_para_restaurar(request, "panel:backups")


@require_POST
def cargar_datos(request):
    """Carga un .zip elegido por el usuario: los datos iniciales o un backup de otra PC."""
    volver = "panel:backups" if Producto.objects.exists() else "panel:bienvenida"
    archivo = request.FILES.get("archivo")
    if archivo is None:
        messages.error(request, "Elegí el archivo .zip con los datos.")
        return redirect(volver)
    carpeta = Path(settings.DATA_DIR) / "cargas"
    ruta = carpeta / f"{uuid.uuid4().hex}.zip"
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        with open(ruta, "wb") as f:
            for parte in archivo.chunks():
                f.write(parte)
        respaldo.validar_zip(ruta)
    except (respaldo.ErrorDeRespaldo, OSError) as e:
        ruta.unlink(missing_ok=True)
        messages.error(request, str(e))
        return redirect(volver)
    pendientes.anotar_restauracion(ruta, borrar_despues=True)
    return _reiniciar_para_restaurar(request, volver)


@require_GET
def descargar_backup(request, nombre):
    backup = _backup_de_la_lista(nombre)
    return FileResponse(open(backup.ruta, "rb"), as_attachment=True, filename=nombre)


# --- Configuración y actualización ----------------------------------------------------


@require_GET
def configuracion(request):
    return render(request, "panel/configuracion.html")


@require_POST
def actualizar(request):
    if actualizador.lista() and ventana.pedir_reinicio():
        return render(request, "panel/reiniciando.html", {"que": "Actualizando"})
    messages.warning(request, "La actualización se instala al cerrar la aplicación.")
    return redirect("panel:inicio")


@require_POST
def buscar_actualizacion(request):
    if not actualizador.habilitado():
        messages.info(request, "En la PC de desarrollo no se buscan actualizaciones.")
        return redirect("panel:configuracion")
    try:
        messages.info(request, actualizador.buscar_y_bajar())
    except actualizador.ErrorDeActualizacion:
        messages.error(request, "No se pudo buscar la última versión. ¿Hay internet? Probá más tarde.")
    return redirect("panel:configuracion")
