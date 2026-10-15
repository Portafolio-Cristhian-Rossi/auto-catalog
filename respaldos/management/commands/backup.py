from django.core.management.base import BaseCommand, CommandError

from respaldos import respaldo


class Command(BaseCommand):
    help = "Hace un backup del inventario (base, fotos y catálogos)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--diario",
            action="store_true",
            help="Solo si todavía no hay un backup de hoy (lo usa iniciar.bat).",
        )

    def handle(self, *args, **opciones):
        try:
            if opciones["diario"]:
                backup = respaldo.respaldo_diario()
                if backup is None:
                    self.stdout.write("Ya hay un backup de hoy.")
                    return
            else:
                backup = respaldo.hacer_backup("manual")
        except respaldo.ErrorDeRespaldo as e:
            raise CommandError(str(e))
        self.stdout.write(
            self.style.SUCCESS(f"Backup creado: {backup.ruta} ({backup.tamano_mb:.1f} MB)")
        )
