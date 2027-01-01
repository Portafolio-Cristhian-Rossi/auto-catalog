"""Lo común a Estructura e Inventario: guardar cada cambio al momento y deshacer el último.

Cada pantalla tiene sus acciones: reciben lo que mandó el javascript y devuelven el aviso.
La respuesta lleva cómo quedó todo, y la pantalla se vuelve a dibujar con eso.
"""

from django.apps import apps
from django.core import serializers
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404


def objeto(modelo, pk):
    """El objeto con ese id, tal como vino en el pedido."""
    if not pk or not pk.isdecimal() or len(pk) > 15:
        raise Http404
    return get_object_or_404(modelo, pk=pk)


def recordar(request, objetos=(), creados=()):
    """Para deshacer: cómo están esos objetos ahora y cuáles son nuevos y habría que sacar."""
    request.deshacer = {
        "como_estaban": serializers.serialize("json", objetos),
        "creados": [[o._meta.label, o.pk] for o in creados],
    }


def deshacer(request, datos):
    guardado = request.session.get("deshacer")
    if not guardado:
        raise ValidationError("Ya no se puede deshacer.")
    try:
        with transaction.atomic():
            for o in serializers.deserialize("json", guardado["como_estaban"]):
                o.save()
            for modelo, pk in guardado["creados"]:
                apps.get_model(modelo).objects.filter(pk=pk).delete()
    except IntegrityError:
        raise ValidationError("No se puede deshacer: ya hay otra cosa con ese nombre o código.")
    return "Listo, quedó como estaba."


def responder(request, acciones, cual, estado):
    if cual not in acciones:
        raise Http404
    request.deshacer = None
    request.ficha = None  # la que tiene que quedar abierta, si la acción lo decide
    try:
        with transaction.atomic():
            aviso = acciones[cual](request, request.POST)
    except ValidationError as e:
        return JsonResponse({"error": " ".join(e.messages), "estado": estado()}, status=400)
    except Http404:
        return JsonResponse({"error": "Eso cambió en otra ventana.", "estado": estado()}, status=404)
    request.session["deshacer"] = request.deshacer
    return JsonResponse({
        "aviso": aviso, "deshacer": bool(request.deshacer), "ficha": request.ficha, "estado": estado(),
    })
