"""Las pantallas propias. Los formularios de carga los sigue haciendo el admin de Django."""

import uuid
from functools import reduce
from operator import and_
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from catalogos import alertas, bosquejo
from catalogos.models import CatalogoGenerado, DisenoCatalogo
from escritorio import actualizador, pendientes, ventana
from inventario.models import Producto, Sistema
from respaldos import respaldo
from respaldos.models import ConfiguracionRespaldos

SIN_STOCK = Q(tipos__productos__estado=Producto.Estado.ACTIVO, tipos__productos__en_stock=False)
FILTROS = {
    "": ("Todos", lambda: Producto.objects.activos()),
    "sin-stock": ("Sin stock", lambda: Producto.objects.sin_stock()),
    "nuevos": ("Nuevos", lambda: Producto.objects.nuevos()),
    "revisar": ("Para revisar", lambda: Producto.objects.filter(revisar=True)),
    "discontinuados": (
        "Discontinuados", lambda: Producto.objects.filter(estado=Producto.Estado.DISCONTINUADO)
    ),
}
POR_PAGINA = 50


def marca_bienvenida():
    """Existe si ya se eligió empezar sin cargar datos."""
    return Path(settings.DATA_DIR) / "bienvenida.ok"


# --- Inicio ---------------------------------------------------------------------------


@require_GET
def inicio(request):
    if not marca_bienvenida().exists() and not Producto.objects.exists():
        return redirect("panel:bienvenida")

    diseno = DisenoCatalogo.obtener()
    puntos = {p.sistema_id: p for p in diseno.puntos.all()}
    partes = list(Sistema.objects.annotate(sin_stock=Count("tipos__productos", filter=SIN_STOCK)))
    for parte in partes:
        parte.punto = puntos.get(parte.pk)
    sin_stock = Producto.objects.sin_stock().order_by("nombre")
    return render(request, "panel/inicio.html", {
        "partes": partes,
        "bici": bosquejo.url_de_imagen(diseno),
        "proporcion": f"{bosquejo.proporcion(diseno):.4f}",
        "catalogos": [alertas.estado(c) for c in alertas.catalogos_vigentes()],
        "sin_stock": sin_stock[:4],
        "total_sin_stock": sin_stock.count(),
        "total_revisar": Producto.objects.filter(revisar=True).count(),
        **alertas.estado_backups(),
    })


@require_GET
def bienvenida(request):
    return render(request, "panel/bienvenida.html")


@require_POST
def empezar_vacio(request):
    marca_bienvenida().touch()
    return redirect("panel:inicio")


# --- Productos ------------------------------------------------------------------------


@require_GET
def productos(request):
    q = request.GET.get("q", "").strip()
    ver = request.GET.get("ver", "")
    ver = ver if ver in FILTROS else ""
    parte = request.GET.get("parte", "")
    parte = int(parte) if parte.isdecimal() and len(parte) < 10 else None

    lista = FILTROS[ver][1]()
    if parte:
        lista = lista.filter(tipo_pieza__sistema=parte)
    if q:
        # Todas las palabras, en cualquier orden y en cualquiera de los campos.
        lista = lista.filter(reduce(and_, (
            Q(codigo__icontains=p) | Q(nombre__icontains=p) | Q(marca__nombre__icontains=p)
            | Q(grupo__nombre__icontains=p) | Q(vinetas__icontains=p)
            for p in q.split()
        )))
    lista = (
        lista.select_related("tipo_pieza__sistema", "marca", "grupo")
        .prefetch_related("fotos", "grupo__fotos")
        .order_by("tipo_pieza__sistema__orden", "tipo_pieza__orden", "nombre", "pk")
    )
    pagina = Paginator(lista, POR_PAGINA).get_page(request.GET.get("pagina"))
    for p in pagina:
        fotos = list(p.fotos.all()) or (list(p.grupo.fotos.all()) if p.grupo else [])
        p.foto = fotos[0].imagen.url if fotos else ""
    return render(request, "panel/productos.html", {
        "pagina": pagina,
        "q": q,
        "ver": ver,
        "parte": parte,
        "filtros": [(clave, nombre) for clave, (nombre, _) in FILTROS.items()],
        "partes": Sistema.objects.all(),
    })


@require_POST
def stock(request, pk):
    """Recibe el valor que tiene que quedar, no "cambialo": repetir el pedido no lo invierte."""
    valor = request.POST.get("en_stock")
    if valor not in ("0", "1"):
        return HttpResponseBadRequest("en_stock tiene que ser 0 o 1")
    producto = get_object_or_404(Producto, pk=pk)
    producto.en_stock = valor == "1"
    producto.save(update_fields=["en_stock", "modificado"])
    return JsonResponse({"en_stock": producto.en_stock, "sin_stock": Producto.objects.sin_stock().count()})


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
