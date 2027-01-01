"""Varios dibujos de la bici, cada uno con sus recuadros.

El que estaba en uso (el estándar o una imagen de la biblioteca) sigue en uso, con los
recuadros donde estaban.
"""

from pathlib import Path

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from PIL import Image, ImageOps

INCLUIDOS = [
    ("clasica", "Clásica"), ("montana", "Montaña"), ("ruta", "Ruta"),
    ("paseo", "Paseo"), ("electrica", "Eléctrica"),
]


def medir(nombre):
    try:
        with Image.open(Path(settings.MEDIA_ROOT) / nombre) as im:
            ancho, alto = ImageOps.exif_transpose(im).size
            return ancho / alto
    except OSError:
        return 1000 / 760


def cargar(apps, schema_editor):
    Dibujo = apps.get_model("catalogos", "Dibujo")
    DisenoCatalogo = apps.get_model("catalogos", "DisenoCatalogo")
    PuntoBosquejo = apps.get_model("catalogos", "PuntoBosquejo")

    dibujos = [Dibujo.objects.create(incluido=clave, nombre=nombre) for clave, nombre in INCLUIDOS]
    for diseno in DisenoCatalogo.objects.all():
        en_uso = dibujos[0]
        if diseno.imagen_indice:
            archivo = diseno.imagen_indice.imagen.name
            en_uso = Dibujo.objects.create(
                nombre=diseno.imagen_indice.nombre, archivo=archivo, proporcion=medir(archivo)
            )
        en_uso.usado = True
        en_uso.save()
        diseno.dibujo = en_uso
        diseno.save()
        PuntoBosquejo.objects.filter(diseno=diseno).update(dibujo=en_uso)


class Migration(migrations.Migration):
    dependencies = [
        ("catalogos", "0007_aspecto"),
        ("inventario", "0007_productos_con_versiones"),
    ]

    operations = [
        migrations.CreateModel(
            name="Dibujo",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=80)),
                ("incluido", models.CharField(blank=True, help_text="Archivo en CARPETA_BICIS; vacío si se subió.", max_length=20)),
                ("archivo", models.FileField(blank=True, upload_to="dibujos/")),
                ("proporcion", models.FloatField(default=1000 / 760, verbose_name="ancho / alto")),
                ("usado", models.BooleanField(default=False, help_text="Ya se eligió alguna vez: sus recuadros son los propios.")),
                ("borrado", models.BooleanField(default=False)),
            ],
            options={"verbose_name": "dibujo de la bici", "verbose_name_plural": "dibujos de la bici", "ordering": ["pk"]},
        ),
        migrations.AddField(
            model_name="disenocatalogo",
            name="dibujo",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+", to="catalogos.dibujo", verbose_name="dibujo de la bici"),
        ),
        migrations.AddField(
            model_name="puntobosquejo",
            name="dibujo",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, related_name="puntos", to="catalogos.dibujo"),
        ),
        migrations.RunPython(cargar, migrations.RunPython.noop),
        migrations.RemoveField(model_name="puntobosquejo", name="diseno"),
        migrations.RemoveField(model_name="disenocatalogo", name="imagen_indice"),
        migrations.AlterField(
            model_name="puntobosquejo",
            name="dibujo",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="puntos", to="catalogos.dibujo"),
        ),
        migrations.AlterField(
            model_name="puntobosquejo",
            name="sistema",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="puntos", to="inventario.sistema"),
        ),
        migrations.AddConstraint(
            model_name="puntobosquejo",
            constraint=models.UniqueConstraint(fields=("dibujo", "sistema"), name="un_recuadro_por_dibujo"),
        ),
    ]
