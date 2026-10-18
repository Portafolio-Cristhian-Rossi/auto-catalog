import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "La primera vez que se abre la aplicación, pide el usuario y la contraseña del panel."

    def handle(self, *args, **opciones):
        Usuario = get_user_model()
        if Usuario.objects.filter(is_superuser=True).exists():
            return

        self.stdout.write("")
        self.stdout.write("Bienvenido. Elegí el usuario y la contraseña con los que vas a entrar al panel.")
        nombre = ""
        while not nombre:
            nombre = input("Usuario: ").strip()

        while True:
            clave = getpass.getpass("Contraseña (no se ve mientras la escribís): ")
            if clave != getpass.getpass("Repetí la contraseña: "):
                self.stdout.write("Las dos contraseñas no coinciden. Probá de nuevo.")
                continue
            try:
                validate_password(clave, Usuario(username=nombre))
            except ValidationError as e:
                self.stdout.write(" ".join(e.messages) + " Probá con otra.")
                continue
            break

        Usuario.objects.create_superuser(nombre, "", clave)
        self.stdout.write(self.style.SUCCESS(f"Listo. Entrá al panel con el usuario {nombre}."))
        self.stdout.write("")
