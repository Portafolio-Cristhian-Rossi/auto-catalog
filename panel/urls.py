from django.urls import path

from . import catalogos, diseno, estructura, productos, views

app_name = "panel"
urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("productos/", productos.pantalla, name="productos"),
    path("productos/<slug:cual>/guardar/", productos.accion, name="productos_accion"),
    path("catalogos/", catalogos.pantalla, name="catalogos"),
    path("catalogos/vista/", catalogos.vista, name="catalogos_vista"),
    path("catalogos/<int:pk>/detalle/", catalogos.detalle, name="catalogos_detalle"),
    path("catalogos/<int:pk>/pagina/<int:numero>/", catalogos.pagina, name="catalogos_pagina"),
    path("catalogos/<slug:cual>/guardar/", catalogos.accion, name="catalogos_accion"),
    path("backups/", views.backups, name="backups"),
    path("backups/hacer/", views.hacer_backup, name="hacer_backup"),
    path("backups/carpeta/", views.carpeta_backups, name="carpeta_backups"),
    path("backups/carpeta/elegir/", views.elegir_carpeta, name="elegir_carpeta"),
    path("backups/cargar/", views.cargar_datos, name="cargar_datos"),
    path("backups/<str:nombre>/restaurar/", views.restaurar, name="restaurar"),
    path("backups/<str:nombre>/descargar/", views.descargar_backup, name="descargar_backup"),
    path("configuracion/", views.configuracion, name="configuracion"),
    path("diseno/", diseno.pantalla, name="diseno"),
    path("diseno/hoja/", diseno.hoja, name="diseno_hoja"),
    path("diseno/<slug:cual>/guardar/", diseno.accion, name="diseno_accion"),
    path("estructura/", estructura.pantalla, {"cual": "bici"}, name="estructura"),
    path("estructura/partes/", estructura.pantalla, {"cual": "partes"}, name="estructura_partes"),
    path("estructura/marcas/", estructura.pantalla, {"cual": "marcas"}, name="estructura_marcas"),
    path("estructura/<slug:cual>/guardar/", estructura.accion, name="estructura_accion"),
    path("bienvenida/", views.bienvenida, name="bienvenida"),
    path("bienvenida/empezar/", views.empezar_vacio, name="empezar_vacio"),
    path("actualizar/", views.actualizar, name="actualizar"),
    path("actualizar/buscar/", views.buscar_actualizacion, name="buscar_actualizacion"),
]
