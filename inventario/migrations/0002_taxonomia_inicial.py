"""Carga la taxonomía inicial (Sistema → Tipo de pieza → atributos) armada a partir
de los catálogos. Después se edita libremente desde el panel."""

from django.db import migrations

# sistema: (tipos de pieza, atributos comunes a todos los tipos del sistema)
TAXONOMIA = {
    "Frenos": (
        ["V-Brake", "Freno a disco mecánico", "Freno a disco hidráulico", "Tacos",
         "Pastillas", "Levas", "Pin y oliva"],
        [("Tipo", ""), ("Material", ""), ("Medida de disco", "mm")],
    ),
    "Transmisión": (
        ["Cambio", "Descarrilador", "Comandos", "Piñón", "Eje centro", "Palancas"],
        [("Velocidades", "vel."), ("Montaje", ""), ("Diámetro de caño", "mm")],
    ),
    "Cables y forros": (
        ["Cable de freno", "Cable de cambio", "Forros"],
        [("Largo", "mm"), ("Inoxidable", "")],
    ),
    "Ruedas": (
        ["Llantas", "Cierres de maza", "Adaptadores de válvula"],
        [("Rodado", ""), ("Tipo de válvula", "")],
    ),
    "Dirección y cabina": (
        ["Puños", "Cinta de manubrio", "Alargue de trabuco", "Espejos"],
        [("Diámetro", "mm")],
    ),
    "Asiento": (
        ["Asientos", "Caños de asiento", "Morzas"],
        [("Uso", ""), ("Diámetro", "mm"), ("Largo", "mm")],
    ),
    "Accesorios": (
        ["Canastos", "Parrillas", "Alforjas", "Luces", "Soporte de parar",
         "Guardabarros", "Estabilizadores"],
        [("Rodado compatible", "")],
    ),
    "Taller": (
        ["Herramientas", "Infladores", "Cepillos"],
        [],
    ),
}

MARCAS = ["Shimano", "SRAM"]


def cargar(apps, schema_editor):
    Sistema = apps.get_model("inventario", "Sistema")
    TipoPieza = apps.get_model("inventario", "TipoPieza")
    Atributo = apps.get_model("inventario", "Atributo")
    Marca = apps.get_model("inventario", "Marca")

    for orden_sistema, (nombre_sistema, (tipos, atributos)) in enumerate(TAXONOMIA.items(), 1):
        sistema, _ = Sistema.objects.get_or_create(
            nombre=nombre_sistema, defaults={"orden": orden_sistema}
        )
        for orden_tipo, nombre_tipo in enumerate(tipos, 1):
            tipo, _ = TipoPieza.objects.get_or_create(
                sistema=sistema, nombre=nombre_tipo, defaults={"orden": orden_tipo}
            )
            for orden_atributo, (nombre_atributo, unidad) in enumerate(atributos, 1):
                Atributo.objects.get_or_create(
                    tipo_pieza=tipo,
                    nombre=nombre_atributo,
                    defaults={"unidad": unidad, "orden": orden_atributo},
                )

    for nombre in MARCAS:
        Marca.objects.get_or_create(nombre=nombre)


class Migration(migrations.Migration):
    dependencies = [
        ("inventario", "0001_initial"),
    ]

    # Al revertir no se borra nada: para entonces puede haber productos cargados.
    operations = [
        migrations.RunPython(cargar, migrations.RunPython.noop),
    ]
