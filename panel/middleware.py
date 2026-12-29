from django.contrib.auth import get_user_model
from django.contrib.auth.middleware import AuthenticationMiddleware
from django.utils.functional import SimpleLazyObject


def usuario_local():
    """El único usuario de la app: no hay login, pero el admin de Django necesita uno.

    Si la base viene de una versión con contraseña, se usa el que ya existía.
    """
    Usuario = get_user_model()
    usuario = Usuario.objects.filter(is_superuser=True, is_staff=True, is_active=True).order_by("pk").first()
    if usuario is None:
        usuario, _ = Usuario.objects.get_or_create(username="local")
        usuario.is_superuser = usuario.is_staff = usuario.is_active = True
        usuario.set_unusable_password()
        usuario.save()
    return usuario


class UsuarioLocalMiddleware(AuthenticationMiddleware):
    """Todos los pedidos entran como el usuario local. El servidor solo atiende a esta PC."""

    def process_request(self, request):
        request.user = SimpleLazyObject(usuario_local)

        async def auser():
            return request.user

        request.auser = auser
