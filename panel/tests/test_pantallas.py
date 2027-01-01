from unittest import mock

from django.urls import reverse

from catalogos.models import CatalogoGenerado
from escritorio import actualizador
from respaldos.models import ConfiguracionRespaldos
from respaldos.respaldo import Backup, ErrorDeRespaldo

from .base import PruebaPanel, crear_producto

MENU = ["panel:inicio", "panel:productos", "panel:catalogos", "panel:backups", "panel:configuracion",
        "panel:estructura", "panel:estructura_partes", "panel:estructura_marcas"]


class Pantallas(PruebaPanel):
    def test_todas_abren_vacias_y_con_datos(self):
        urls = [reverse(u) for u in MENU] + ["/admin/catalogos/catalogogenerado/add/"]
        for vuelta in range(2):
            for url in urls:
                with self.subTest(url=url, vuelta=vuelta):
                    self.assertEqual(self.client.get(url).status_code, 200)
            crear_producto(f"FR-{vuelta}")
            CatalogoGenerado.objects.create(tipo="completo", archivo="catalogos/x.pdf")

    def test_configuracion_enlaza_todo_lo_que_se_edita(self):
        r = self.client.get(reverse("panel:configuracion"))
        self.assertContains(r, reverse("admin:catalogos_imagen_changelist"))

    def test_del_admin_siempre_se_puede_volver(self):
        p = crear_producto("FR-1")
        tipo = p.tipo_pieza
        casos = {
            reverse("admin:inventario_tipopieza_change", args=[tipo.pk]):
                f"{reverse('panel:estructura_partes')}?parte={tipo.sistema_id}",
            reverse("admin:inventario_tipopieza_history", args=[tipo.pk]):
                reverse("admin:inventario_tipopieza_change", args=[tipo.pk]),
            reverse("admin:inventario_tipopieza_delete", args=[tipo.pk]):
                reverse("admin:inventario_tipopieza_change", args=[tipo.pk]),
            reverse("admin:catalogos_imagen_changelist"): reverse("panel:configuracion"),
            reverse("admin:catalogos_imagen_add"): reverse("admin:catalogos_imagen_changelist"),
            reverse("admin:catalogos_catalogogenerado_add"): reverse("panel:catalogos"),
        }
        for url, destino in casos.items():
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), f'class="boton volver" href="{destino}"')

    def test_sin_volver_donde_no_hace_falta(self):
        for url in (reverse("admin:catalogos_disenocatalogo_change", args=[1]),
                    reverse("admin:inventario_marca_add") + "?_popup=1"):
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), 'class="boton volver"')

    def test_carpeta_de_backups(self):
        r = self.client.post(reverse("panel:carpeta_backups"), {"carpeta": "relativa"}, follow=True)
        self.assertContains(r, "ruta completa")
        self.assertEqual(ConfiguracionRespaldos.obtener().carpeta, "")

    @mock.patch("respaldos.respaldo.hacer_backup", side_effect=ErrorDeRespaldo("disco desconectado"))
    def test_backup_que_falla_avisa(self, _):
        self.assertContains(self.client.post(reverse("panel:hacer_backup"), follow=True), "disco desconectado")

    def test_descargar_solo_de_la_lista(self):
        self.assertEqual(self.client.get(reverse("panel:descargar_backup", args=["x.zip"])).status_code, 404)

    @mock.patch.object(actualizador, "lista", return_value="9.9.9")
    def test_aviso_de_version_lista(self, _):
        self.assertContains(self.client.get("/"), "La versión 9.9.9 está lista")
        self.assertContains(self.client.get("/admin/inventario/marca/"), "La versión 9.9.9 está lista")

    @mock.patch.object(actualizador, "habilitado", return_value=True)
    @mock.patch.object(actualizador, "buscar_y_bajar", side_effect=actualizador.ErrorDeActualizacion("sin red"))
    def test_buscar_sin_internet(self, *_):
        r = self.client.post(reverse("panel:buscar_actualizacion"), follow=True)
        self.assertContains(r, "¿Hay internet?")
