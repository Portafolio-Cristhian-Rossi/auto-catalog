from django.core.management.base import BaseCommand, CommandError

from catalogos.generador import ErrorDeGeneracion, generar
from catalogos.models import CatalogoGenerado


class Command(BaseCommand):
    help = "Genera un catálogo PDF (lo mismo que el botón del panel)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--tipo", choices=CatalogoGenerado.Tipo.values, default=CatalogoGenerado.Tipo.COMPLETO
        )
        parser.add_argument("--titulo", default="")
        parser.add_argument("--incluir-sin-stock", action="store_true")

    def handle(self, *args, **opciones):
        catalogo = CatalogoGenerado(
            tipo=opciones["tipo"],
            titulo=opciones["titulo"],
            incluir_sin_stock=opciones["incluir_sin_stock"],
        )
        try:
            generar(catalogo)
        except ErrorDeGeneracion as e:
            raise CommandError(str(e))
        self.stdout.write(
            self.style.SUCCESS(
                f'"{catalogo}": {catalogo.items.count()} productos, {catalogo.paginas} páginas'
            )
        )
        self.stdout.write(catalogo.archivo.path)
