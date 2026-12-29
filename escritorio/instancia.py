"""Una sola copia de la app abierta: un mutex con nombre de Windows.

El instalador espera a que se libere ese mismo mutex antes de reemplazar archivos (ver
instalador/autocatalog.iss): si se cambia el nombre, hay que cambiarlo en los dos lados.
"""

import ctypes
import time
from ctypes import wintypes

NOMBRE = "AutoCatalog"
INSTALADOR = "AutoCatalogSetup"  # existe mientras el instalador está trabajando
SINCRONIZAR = 0x00100000
YA_EXISTE = 183
RESTAURAR = 9

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenMutexW.restype = wintypes.HANDLE
kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.IsIconic.argtypes = user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]

_mutex = None


def tomar(nombre=NOMBRE):
    """True si esta es la única copia abierta. Windows lo libera solo si el proceso muere."""
    global _mutex
    manija = kernel32.CreateMutexW(None, False, nombre)
    if ctypes.get_last_error() == YA_EXISTE:
        kernel32.CloseHandle(manija)
        return False
    _mutex = manija
    return True


def existe(nombre):
    manija = kernel32.OpenMutexW(SINCRONIZAR, False, nombre)
    if manija:
        kernel32.CloseHandle(manija)
    return bool(manija)


def esperar_instalador(segundos):
    """True si no hay (o ya terminó) una instalación en curso."""
    limite = time.monotonic() + segundos
    while existe(INSTALADOR):
        if time.monotonic() >= limite:
            return False
        time.sleep(0.3)
    return True


def soltar():
    global _mutex
    if _mutex:
        kernel32.CloseHandle(_mutex)
        _mutex = None


def traer_al_frente(titulo=NOMBRE, espera=15):
    """Muestra la ventana ya abierta. Espera un poco: la otra copia puede estar arrancando."""
    limite = time.monotonic() + espera
    while time.monotonic() < limite:
        if ventana := user32.FindWindowW(None, titulo):
            if user32.IsIconic(ventana):
                user32.ShowWindow(ventana, RESTAURAR)
            user32.SetForegroundWindow(ventana)
            return True
        time.sleep(0.3)
    return False
