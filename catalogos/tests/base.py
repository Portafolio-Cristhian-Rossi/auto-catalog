from catalogos.admin import DisenoCatalogoAdmin
from catalogos.models import DisenoCatalogo


def datos_del_diseno(**cambios):
    """El formulario de la pantalla de diseño tal como está guardado, más los cambios."""
    diseno = DisenoCatalogo.obtener()
    datos = {c: getattr(diseno, c) for c in DisenoCatalogoAdmin.ASPECTO}
    return datos | {
        "nombre_negocio": diseno.nombre_negocio, "textos_sobre_imagenes": "on",
        "indice_con_bosquejo": "on",
        "aperturas-TOTAL_FORMS": "0", "aperturas-INITIAL_FORMS": "0",
    } | cambios
