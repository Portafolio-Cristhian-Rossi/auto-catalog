"""Lo que hay que hacer con la base cerrada: se anota y se hace al volver a abrir la app.

En Windows no se puede reemplazar la base mientras el servidor la tiene abierta, así que
restaurar un backup es anotarlo acá y reiniciar.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings


@dataclass
class Resultado:
    ok: bool
    texto: str


# Lo que se le cuenta al usuario en la primera pantalla después de abrir.
_aviso = None


def archivo():
    return Path(settings.DATA_DIR) / "pendiente.json"


def hay():
    return archivo().exists()


def anotar_restauracion(ruta, borrar_despues=False):
    datos = {"restaurar": str(ruta), "borrar_despues": borrar_despues}
    archivo().write_text(json.dumps(datos), encoding="utf-8")


def ejecutar():
    """Hace lo anotado. Se borra antes de empezar: un fallo no se repite en cada arranque."""
    from django.core.management import call_command

    from respaldos import respaldo

    if not hay():
        return None
    texto = archivo().read_text(encoding="utf-8")
    archivo().unlink()
    ruta = None
    try:
        datos = json.loads(texto)
        ruta = Path(datos["restaurar"])
        respaldo.restaurar(ruta)
        call_command("migrate", interactive=False, verbosity=0)
    except respaldo.ErrorDeRespaldo as e:
        return Resultado(False, f"No se cargaron los datos: {e}")
    except (ValueError, KeyError, TypeError):
        return Resultado(False, "No se cargaron los datos: la anotación estaba dañada. Volvé a intentarlo.")
    finally:
        if ruta and datos.get("borrar_despues"):
            ruta.unlink(missing_ok=True)
    return Resultado(True, "Datos cargados. Lo que había antes quedó guardado en un backup.")


def dejar_aviso(resultado):
    global _aviso
    _aviso = resultado


def tomar_aviso():
    global _aviso
    aviso, _aviso = _aviso, None
    return aviso
