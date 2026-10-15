"""Tipos de pieza que aparecen en el catálogo LATEST: "Mazas" (maza contrapedal) e
"Indumentaria" (chaleco reflectivo)."""

from django.db import migrations

# sistema: [(tipo de pieza, atributos)]
TIPOS_NUEVOS = {
    "Ruedas": [("Mazas", [("Agujeros", "")])],
    "Accesorios": [("Indumentaria", [("Talle", "")])],
}


def cargar(apps, schema_editor):
    Sistema = apps.get_model("inventario", "Sistema")
    TipoPieza = apps.get_model("inventario", "TipoPieza")
    Atributo = apps.get_model("inventario", "Atributo")

    for nombre_sistema, tipos in TIPOS_NUEVOS.items():
        sistema = Sistema.objects.filter(nombre=nombre_sistema).first()
        if sistema is None:  # la taxonomía se editó en el panel: no se fuerza nada
            continue
        for nombre_tipo, atributos in tipos:
            tipo, creado = TipoPieza.objects.get_or_create(
                sistema=sistema, nombre=nombre_tipo, defaults={"orden": sistema.tipos.count() + 1}
            )
            if creado:
                for orden, (nombre_atributo, unidad) in enumerate(atributos, 1):
                    Atributo.objects.create(
                        tipo_pieza=tipo, nombre=nombre_atributo, unidad=unidad, orden=orden
                    )


class Migration(migrations.Migration):
    dependencies = [
        ("inventario", "0005_remove_sistema_imagen_portada"),
    ]

    # Al revertir no se borra nada: para entonces puede haber productos cargados.
    operations = [
        migrations.RunPython(cargar, migrations.RunPython.noop),
    ]
