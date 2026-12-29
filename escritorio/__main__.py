"""Abre la app: python -m escritorio. Con --probar, solo comprueba que levanta."""

import argparse
import ctypes
import logging
import os
import subprocess
import sys
import winreg
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TAMANO_REGISTRO = 1_000_000
WEBVIEW2 = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def cartel(texto):
    ctypes.windll.user32.MessageBoxW(None, texto, "AutoCatalog", 0x30)


def cartel_aparte(texto):
    """Desde otro proceso: este tiene que terminar ya, para no trabar al instalador."""
    subprocess.Popen(
        ["powershell", "-NoProfile", "-Command",
         "Add-Type -AssemblyName System.Windows.Forms; "
         f"[void][Windows.Forms.MessageBox]::Show('{texto}', 'AutoCatalog')"],
        cwd=os.environ.get("SystemRoot", "C:\\"), creationflags=subprocess.CREATE_NO_WINDOW,
    )


def hay_webview2():
    for raiz, clave in (
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\{WEBVIEW2}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\{WEBVIEW2}"),
        (winreg.HKEY_CURRENT_USER, rf"Software\{WEBVIEW2}"),
    ):
        try:
            with winreg.OpenKey(raiz, clave) as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            pass
    return False


def preparar_registro(carpeta):
    """Con pythonw no hay consola: lo que se escribiría ahí va a data/registro.log."""
    if sys.stderr is not None:
        return
    archivo = carpeta / "registro.log"
    if archivo.exists() and archivo.stat().st_size > TAMANO_REGISTRO:
        archivo.write_bytes(archivo.read_bytes()[-TAMANO_REGISTRO // 2:])
    sys.stdout = sys.stderr = open(archivo, "a", encoding="utf-8", errors="replace", buffering=1)


def probar():
    import urllib.request

    from .servidor import Servidor
    from .ventana import preparar

    preparar()
    servidor = Servidor()
    url = servidor.iniciar()
    try:
        for direccion in ("", "admin/inventario/marca/", "static/admin/css/base.css"):
            with urllib.request.urlopen(url + direccion, timeout=30) as r:
                print(r.status, direccion or "inicio")
    finally:
        servidor.detener()


def main():
    parser = argparse.ArgumentParser(prog="escritorio")
    parser.add_argument("--probar", action="store_true", help="levanta sin ventana, comprueba y sale")
    # La abre el propio instalador al terminar: todavía se está cerrando.
    parser.add_argument("--recien-instalada", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--aviso", default="", help=argparse.SUPPRESS)
    opciones = parser.parse_args()

    from . import instancia

    if not opciones.probar:
        # Sin ventana todavía, la otra copia puede estar cerrándose: se prueba una vez más.
        if not instancia.tomar() and (instancia.traer_al_frente() or not instancia.tomar()):
            return 0
        if not instancia.esperar_instalador(30 if opciones.recien_instalada else 0):
            cartel_aparte("Se está instalando una actualización. Esperá un minuto y volvé a abrir.")
            return 0

    os.chdir(RAIZ)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.conf import settings

    preparar_registro(settings.DATA_DIR)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    import django

    django.setup()

    if opciones.probar:
        probar()
        return 0

    if not hay_webview2():
        cartel(
            "Falta un componente de Windows (Microsoft Edge WebView2).\n\n"
            "Instalalo desde https://developer.microsoft.com/microsoft-edge/webview2 y volvé a abrir."
        )
        return 1

    from . import actualizador, ventana

    reabrir = ventana.abrir(opciones.aviso)
    tenia_version = actualizador.lista()
    if actualizador.instalar(reabrir):
        return 0  # si hay que volver a abrir, lo hace el instalador
    if reabrir:
        instancia.soltar()
        comando = [sys.executable, "-m", "escritorio"]
        if tenia_version:
            comando += ["--aviso", "No se pudo instalar la actualización: revisá que se pueda hacer un backup."]
        subprocess.Popen(comando, cwd=RAIZ)
    return 0


if __name__ == "__main__":
    codigo = main()
    # Sin esperar a los hilos de la ventana: ya se cerró todo lo que importa.
    for salida in (sys.stdout, sys.stderr):
        if salida:
            salida.flush()
    os._exit(codigo)
