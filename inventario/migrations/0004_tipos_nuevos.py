"""Tipos de pieza que aparecieron al extraer los catálogos PDF y no estaban en la
taxonomía inicial."""

from django.db import migrations

# sistema: [(tipo de pieza, atributos)]
TIPOS_NUEVOS = {
    "Cables y forros": [("Terminales", [])],
    "Transmisión": [("Platos", [("Dientes", "")]), ("Pedales", [])],
    "Dirección y cabina": [("Manubrios", [("Diámetro", "mm"), ("Largo", "cm")])],
    "Accesorios": [
        ("Portacaramañolas", []),
        ("Guantes", []),
        ("Ganchos de pared", []),
        ("Pegs", []),
        ("Candados", []),
    ],
}


def cargar(apps, schema_editor):
    Sistema = apps.get_model("inventario", "Sistema")
    TipoPieza = apps.get_model("inventario", "TipoPieza")
    Atributo = apps.get_model("inventario", "Atributo")

    for nombre_sistema, tipos in TIPOS_NUEVOS.items():
        sistema = Sistema.objects.get(nombre=nombre_sistema)
        siguiente = sistema.tipos.count() + 1
        for nombre_tipo, atributos in tipos:
            tipo, creado = TipoPieza.objects.get_or_create(
                sistema=sistema, nombre=nombre_tipo, defaults={"orden": siguiente}
            )
            siguiente += creado
            for orden, (nombre_atributo, unidad) in enumerate(atributos, 1):
                Atributo.objects.get_or_create(
                    tipo_pieza=tipo,
                    nombre=nombre_atributo,
                    defaults={"unidad": unidad, "orden": orden},
                )


class Migration(migrations.Migration):
    dependencies = [
        ("inventario", "0003_stock_si_no"),
    ]

    # Al revertir no se borra nada: para entonces puede haber productos cargados.
    operations = [
        migrations.RunPython(cargar, migrations.RunPython.noop),
    ]
