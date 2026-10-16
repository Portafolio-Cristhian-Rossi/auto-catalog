"""Ubica las secciones de la taxonomía inicial sobre el dibujo estándar de la bici.

Las etiquetas van en una fila arriba y otra abajo de la bici; cada una con una línea a
su parte (Taller no es una parte: va sin línea). Después se acomodan en el editor.
"""

from django.db import migrations

# sistema: (etiqueta x, etiqueta y, parte x, parte y) en % del dibujo (1000 × 760)
PUNTOS = {
    "Accesorios": (12.5, 7, 25.0, 42.8),  # parrilla
    "Asiento": (37.5, 7, 39.8, 27.0),  # asiento
    "Cables y forros": (62.5, 7, 55.5, 35.0),  # tubo superior
    "Dirección y cabina": (87.5, 7, 74.5, 29.3),  # manubrio
    "Ruedas": (12.5, 93, 13.0, 77.6),  # llanta trasera
    "Transmisión": (37.5, 93, 47.0, 63.2),  # plato
    "Taller": (62.5, 93, None, None),
    "Frenos": (87.5, 93, 79.9, 56.2),  # disco y caliper delantero
}


def cargar(apps, schema_editor):
    Sistema = apps.get_model("inventario", "Sistema")
    DisenoCatalogo = apps.get_model("catalogos", "DisenoCatalogo")
    PuntoBosquejo = apps.get_model("catalogos", "PuntoBosquejo")

    diseno, _ = DisenoCatalogo.objects.get_or_create(pk=1)
    for sistema in Sistema.objects.filter(nombre__in=PUNTOS):
        ex, ey, px, py = PUNTOS[sistema.nombre]
        PuntoBosquejo.objects.get_or_create(
            sistema=sistema,
            defaults={"diseno": diseno, "etiqueta_x": ex, "etiqueta_y": ey, "parte_x": px, "parte_y": py},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("catalogos", "0003_bosquejo_indice"),
        ("inventario", "0006_tipos_latest"),
    ]

    operations = [
        migrations.RunPython(cargar, migrations.RunPython.noop),
    ]
