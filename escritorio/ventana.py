"""La ventana de la app y el orden en que se abre y se cierra todo."""

import html
import logging
import threading

from django.conf import settings

from . import actualizador, instancia, pendientes
from .servidor import Servidor

logger = logging.getLogger(__name__)

PANTALLA = """<!doctype html><html lang="es"><meta charset="utf-8"><body style="margin:0;height:100vh;
display:grid;place-items:center;font:17px 'Segoe UI',sans-serif;color:#1d1d1d;background:#fff">
<div style="max-width:560px;padding:24px">{}</div></body></html>"""

ICONO = "autocatalog.ico"

_ventana = None
_reiniciar = False


def pedir_reinicio():
    """Cierra la ventana para que la app se vuelva a abrir. False si no hay ventana."""
    global _reiniciar
    if _ventana is None:
        return False
    _reiniciar = True
    # Con una pausa: primero tiene que llegar la respuesta a la pantalla.
    threading.Timer(0.5, _ventana.destroy).start()
    return True


def elegir_carpeta():
    """El cuadro de Windows para elegir una carpeta. "" si se cancela o no hay ventana."""
    if _ventana is None:
        return ""
    from webview import FileDialog

    elegida = _ventana.create_file_dialog(FileDialog.FOLDER)
    return elegida[0] if elegida else ""


def preparar():
    """Deja la base lista. Es lo que hay que hacer antes de atender la primera pantalla."""
    from django.core.management import call_command

    from respaldos import respaldo

    respaldo.respaldar_antes_de_migrar()
    call_command("migrate", interactive=False, verbosity=0)
    if resultado := pendientes.ejecutar():
        pendientes.dejar_aviso(resultado)
    try:
        respaldo.respaldo_diario()
    except respaldo.ErrorDeRespaldo:
        # Disco externo desconectado: la app abre igual y el inicio avisa.
        logger.exception("No se pudo hacer el backup diario")


def abrir(aviso=""):
    """Muestra la ventana hasta que se cierra. Devuelve True si hay que volver a abrir."""
    global _ventana
    import webview

    if aviso:
        pendientes.dejar_aviso(pendientes.Resultado(False, aviso))
    servidor = Servidor()
    preparada = threading.Event()

    def arrancar():
        try:
            # Antes que nada: si esta versión no abre, tiene que poder llegar la que lo arregle.
            actualizador.limpiar()
            actualizador.vigilar()
            preparar()
            url = servidor.iniciar()
            ventana.load_url(url)
        except Exception as e:
            logger.exception("No se pudo abrir la app")
            registro = html.escape(str(settings.DATA_DIR / "registro.log"))
            ventana.load_html(PANTALLA.format(
                "<h1 style='font-size:24px'>No se pudo abrir</h1>"
                f"<p>{html.escape(str(e))}</p><p>Cerrá y volvé a abrir; si "
                f"sigue igual, pasale este archivo a quien te instaló el programa:<br><b>{registro}</b></p>"
            ))
        finally:
            preparada.set()

    webview.settings["ALLOW_DOWNLOADS"] = True
    ventana = _ventana = webview.create_window(
        instancia.NOMBRE, html=PANTALLA.format("Abriendo…"), width=1280, height=800, min_size=(900, 600),
    )
    webview.start(arrancar, gui="edgechromium", icon=_icono())
    _ventana = None
    # Si se cerró mientras abría, se espera: cortar una migración a la mitad es peor.
    preparada.wait(120)
    servidor.detener()
    return _reiniciar


def _icono():
    icono = settings.BASE_DIR / ICONO
    return str(icono) if icono.exists() else None
