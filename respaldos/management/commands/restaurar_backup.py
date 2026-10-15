from django.core.management.base import BaseCommand, CommandError

from respaldos import respaldo


class Command(BaseCommand):
    help = "Restaura un backup: reemplaza la base, las fotos y los catálogos. Con la app cerrada."

    def add_arguments(self, parser):
        parser.add_argument("zip", nargs="?", help="Backup a restaurar. Sin esto, lista los que hay.")
        parser.add_argument("--si", action="store_true", help="No pedir confirmación.")

    def handle(self, *args, **opciones):
        if not opciones["zip"]:
            backups = respaldo.listar()
            if not backups:
                self.stdout.write("No hay backups en la carpeta configurada.")
            for b in backups:
                self.stdout.write(f"{b.fecha:%d/%m/%Y %H:%M}  {b.motivo_legible:<30} {b.ruta}")
            return

        if not opciones["si"]:
            respuesta = input(
                "Esto reemplaza TODO el inventario por el del backup "
                "(antes se guarda un backup del estado actual). ¿Seguir? [s/N] "
            )
            if respuesta.strip().lower() not in ("s", "si", "sí"):
                self.stdout.write("Cancelado.")
                return
        try:
            previo = respaldo.restaurar(opciones["zip"])
        except respaldo.ErrorDeRespaldo as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS("Backup restaurado."))
        self.stdout.write(f"El estado anterior quedó guardado en {previo.ruta}")
        self.stdout.write("Al abrir la aplicación con iniciar.bat se actualiza la base si hace falta.")
