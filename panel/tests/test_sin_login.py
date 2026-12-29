from django.contrib import admin
from django.contrib.auth.models import Group, User
from django.test import TestCase


class SinLogin(TestCase):
    URL = "/admin/inventario/marca/"

    def test_entra_directo_sin_usuarios(self):
        self.assertEqual(self.client.get(self.URL).status_code, 200)
        usuario = User.objects.get()
        self.assertEqual(usuario.username, "local")
        self.assertFalse(usuario.has_usable_password())

    def test_usa_el_superusuario_que_ya_existia(self):
        User.objects.create_superuser("anterior", "", "x")
        self.assertEqual(self.client.get(self.URL).status_code, 200)
        self.assertEqual(User.objects.count(), 1)

    def test_un_usuario_comun_llamado_local_no_molesta(self):
        User.objects.create_user("local")
        self.assertEqual(self.client.get(self.URL).status_code, 200)

    def test_login_y_logout_vuelven_al_inicio(self):
        for url in ("/admin/login/", "/admin/logout/"):
            self.assertRedirects(self.client.get(url), "/", fetch_redirect_response=False)

    def test_no_se_administran_usuarios(self):
        self.assertFalse(admin.site.is_registered(User))
        self.assertFalse(admin.site.is_registered(Group))
