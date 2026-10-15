import logging

from django.utils import timezone

from .respaldo import respaldo_diario

logger = logging.getLogger(__name__)


class RespaldoDiarioMiddleware:
    """Hace el backup del día con el primer pedido de cada día.

    iniciar.bat también lo hace al arrancar, pero la app puede quedar abierta varios
    días seguidos. Si falla (por ejemplo, el disco externo no está conectado) no se
    corta nada: la pantalla de inicio muestra cuándo fue el último backup.
    """

    ultimo_chequeo = None

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        hoy = timezone.localdate()
        if RespaldoDiarioMiddleware.ultimo_chequeo != hoy:
            # Se marca antes de intentar: si falla, no se reintenta en cada pedido.
            RespaldoDiarioMiddleware.ultimo_chequeo = hoy
            try:
                respaldo_diario()
            except Exception:
                logger.exception("No se pudo hacer el backup diario")
        return self.get_response(request)
