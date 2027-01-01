from django.urls import path, re_path

from . import partes, views

app_name = "panel"
urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("productos/", views.productos, name="productos"),
    path("productos/<int:pk>/stock/", views.stock, name="stock"),
    path("catalogos/", views.catalogos, name="catalogos"),
    path("backups/", views.backups, name="backups"),
    path("backups/hacer/", views.hacer_backup, name="hacer_backup"),
    path("backups/carpeta/", views.carpeta_backups, name="carpeta_backups"),
    path("backups/carpeta/elegir/", views.elegir_carpeta, name="elegir_carpeta"),
    path("backups/cargar/", views.cargar_datos, name="cargar_datos"),
    path("backups/<str:nombre>/restaurar/", views.restaurar, name="restaurar"),
    path("backups/<str:nombre>/descargar/", views.descargar_backup, name="descargar_backup"),
    path("configuracion/", views.configuracion, name="configuracion"),
    path("configuracion/partes/", partes.partes, name="partes"),
    path("configuracion/partes/agregar/", partes.agregar, name="agregar_parte"),
    path("configuracion/partes/ordenar/", partes.ordenar, name="ordenar_partes"),
    re_path(r"^configuracion/partes/(?P<clase>parte|hijo)/(?P<pk>\d+)/renombrar/$", partes.renombrar, name="renombrar_parte"),
    re_path(r"^configuracion/partes/(?P<clase>parte|hijo)/(?P<pk>\d+)/borrar/$", partes.borrar, name="borrar_parte"),
    path("bienvenida/", views.bienvenida, name="bienvenida"),
    path("bienvenida/empezar/", views.empezar_vacio, name="empezar_vacio"),
    path("actualizar/", views.actualizar, name="actualizar"),
    path("actualizar/buscar/", views.buscar_actualizacion, name="buscar_actualizacion"),
]
