"""El stock pasa de cantidad a sí/no: requisito: el negocio no
lleva cantidades, solo registra si tiene o no cada producto."""

from django.db import migrations, models


def cantidad_a_si_no(apps, schema_editor):
    Producto = apps.get_model("inventario", "Producto")
    Producto.objects.filter(stock_actual=0).update(en_stock=False)


def si_no_a_cantidad(apps, schema_editor):
    Producto = apps.get_model("inventario", "Producto")
    Producto.objects.filter(en_stock=True).update(stock_actual=1)


class Migration(migrations.Migration):
    dependencies = [
        ("inventario", "0002_taxonomia_inicial"),
    ]

    operations = [
        migrations.AddField(
            model_name="producto",
            name="en_stock",
            field=models.BooleanField(
                default=True,
                help_text="Desmarcalo cuando no haya: el producto sale del catálogo o aparece como SIN STOCK.",
                verbose_name="en stock",
            ),
        ),
        migrations.RunPython(cantidad_a_si_no, si_no_a_cantidad),
        migrations.RemoveField(model_name="producto", name="stock_actual"),
        migrations.RemoveField(model_name="producto", name="stock_minimo"),
    ]
