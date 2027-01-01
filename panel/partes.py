"""La pantalla de las partes de la bici: cada parte con sus hijos (los tipos de pieza)."""

import json

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Prefetch
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from catalogos.models import PuntoBosquejo
from inventario.models import Sistema, TipoPieza

MODELOS = {"parte": Sistema, "hijo": TipoPieza}


@require_GET
def partes(request):
    hijos = TipoPieza.objects.annotate(cantidad=Count("productos")).order_by("orden", "nombre")
    lista = list(Sistema.objects.prefetch_related(Prefetch("tipos", hijos, to_attr="hijos")))
    en_la_bici = set(PuntoBosquejo.objects.values_list("sistema_id", flat=True))
    for p in lista:
        p.cantidad = sum(h.cantidad for h in p.hijos)
        p.en_la_bici = p.pk in en_la_bici
    return render(request, "panel/partes.html", {"partes": lista})


def _error_de_nombre(modelo, nombre, parte=None, menos=None):
    """Por qué no se puede usar ese nombre, o "". parte: la del hijo."""
    if not nombre:
        return "Escribí un nombre."
    if len(nombre) > modelo._meta.get_field("nombre").max_length:
        return "El nombre es demasiado largo."
    otros = modelo.objects.exclude(pk=menos)
    if modelo is TipoPieza:
        otros = otros.filter(sistema=parte)
    # En Python: SQLite no iguala mayúsculas con tilde.
    if nombre.casefold() in {n.casefold() for n in otros.values_list("nombre", flat=True)}:
        donde = f" en {parte}" if parte else ""
        return f"Ya existe “{nombre}”{donde}."
    return ""


def _volver(pk=None):
    return redirect(reverse("panel:partes") + (f"#parte-{pk}" if pk else ""))


@require_POST
def agregar(request):
    """Con "parte" agrega un hijo; sin "parte", una parte. Van al final."""
    nombre = " ".join(request.POST.get("nombre", "").split())
    parte = None
    if request.POST.get("parte"):
        parte = get_object_or_404(Sistema, pk=request.POST["parte"])
    modelo = TipoPieza if parte else Sistema
    error = _error_de_nombre(modelo, nombre, parte)
    if error:
        messages.error(request, error)
        return _volver(parte and parte.pk)
    hermanos = parte.tipos.all() if parte else Sistema.objects.all()
    orden = max(hermanos.values_list("orden", flat=True), default=0) + 1
    nuevo = modelo.objects.create(nombre=nombre, orden=orden, **({"sistema": parte} if parte else {}))
    return _volver(parte.pk if parte else nuevo.pk)


@require_POST
def renombrar(request, clase, pk):
    objeto = get_object_or_404(MODELOS[clase], pk=pk)
    nombre = " ".join(request.POST.get("nombre", "").split())
    error = _error_de_nombre(MODELOS[clase], nombre, getattr(objeto, "sistema", None), menos=pk)
    if error:
        return JsonResponse({"error": error}, status=400)
    objeto.nombre = nombre
    objeto.save(update_fields=["nombre"])
    return JsonResponse({"nombre": nombre})


@require_POST
def borrar(request, clase, pk):
    objeto = get_object_or_404(MODELOS[clase], pk=pk)
    with transaction.atomic():
        tipos = objeto.tipos.all() if clase == "parte" else TipoPieza.objects.filter(pk=pk)
        cantidad = tipos.aggregate(n=Count("productos"))["n"]
        if cantidad:
            messages.error(
                request,
                f"No se puede borrar “{objeto.nombre}”: tiene {cantidad} "
                f"producto{'s' if cantidad > 1 else ''}, contando los discontinuados. "
                "Pasalos antes a otro lugar.",
            )
            return _volver(pk if clase == "parte" else objeto.sistema_id)
        tipos.delete()
        if clase == "parte":
            objeto.delete()
    messages.success(request, f"Se borró “{objeto.nombre}”.")
    return _volver(objeto.sistema_id if clase == "hijo" else None)


@require_POST
def ordenar(request):
    """Recibe la lista entera: [[parte, [hijo, hijo…]], …], en el orden en que quedó."""
    try:
        orden = [(int(p), [int(h) for h in hijos]) for p, hijos in json.loads(request.POST.get("orden", ""))]
    except (ValueError, TypeError):
        return JsonResponse({"error": "No se entendió el orden."}, status=400)
    with transaction.atomic():
        partes = {p.pk: p for p in Sistema.objects.all()}
        hijos = {h.pk: h for h in TipoPieza.objects.all()}
        ids_hijos = [h for _, lista in orden for h in lista]
        if sorted(p for p, _ in orden) != sorted(partes) or sorted(ids_hijos) != sorted(hijos):
            return JsonResponse({"error": "La lista cambió en otra ventana."}, status=409)
        for i, (pk, lista) in enumerate(orden, 1):
            partes[pk].orden = i
            nombres = set()
            for j, h in enumerate(lista, 1):
                hijo = hijos[h]
                if hijo.nombre.casefold() in nombres:
                    return JsonResponse(
                        {"error": f"“{partes[pk].nombre}” ya tiene “{hijo.nombre}”."}, status=400
                    )
                nombres.add(hijo.nombre.casefold())
                hijo.sistema, hijo.orden = partes[pk], j
        Sistema.objects.bulk_update(partes.values(), ["orden"])
        TipoPieza.objects.bulk_update(hijos.values(), ["sistema", "orden"])
    return JsonResponse({
        "cantidades": {
            p.pk: p.n for p in Sistema.objects.annotate(n=Count("tipos__productos"))
        }
    })
