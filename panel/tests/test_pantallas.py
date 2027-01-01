from unittest import mock

from django.urls import reverse

from catalogos.models import CatalogoGenerado
from escritorio import actualizador
from respaldos.models import ConfiguracionRespaldos
from respaldos.respaldo import Backup, ErrorDeRespaldo

from .base import PruebaPanel, crear_producto

MENU = ["panel:inicio", "panel:productos", "panel:catalogos", "panel:backups", "panel:configuracion", "panel:partes"]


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
        for modelo in ("inventario_marca", "inventario_etiqueta",
                       "inventario_grupoversiones", "catalogos_imagen"):
            self.assertContains(r, reverse(f"admin:{modelo}_changelist"))
        self.assertContains(r, reverse("panel:partes"))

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
