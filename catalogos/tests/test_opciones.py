import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

import pymupdf
from django.test import TestCase
from django.utils import timezone

from catalogos import alertas, disenos, generador
from catalogos.models import CatalogoGenerado, DisenoCatalogo
from inventario.models import GrupoVersiones, Marca, Producto, Sistema
from panel.tests.base import crear_producto


class Impresora:
    """En lugar del navegador: guarda el html y deja un PDF en blanco con esas páginas."""

    def __call__(self, html, destino):
        self.html = html
        with pymupdf.open() as doc:
            for _ in re.findall(r'<section class="pagina', html):
                doc.new_page(width=595, height=842)
            doc.save(destino)


def imprimir_de_mentira(prueba):
    impresora = Impresora()
    for donde, que in ((generador, "imprimir_pdf"), (generador.respaldo, "hacer_backup")):
        parche = mock.patch.object(donde, que, impresora if que == "imprimir_pdf" else mock.Mock())
        parche.start()
        prueba.addCleanup(parche.stop)
    return impresora


def borrar_pdf(prueba, catalogo):
    prueba.addCleanup(Path(catalogo.archivo.path).unlink, missing_ok=True)
    return catalogo


class PruebaOpciones(TestCase):
    def setUp(self):
        self.impresora = imprimir_de_mentira(self)
        self.freno = crear_producto("FR-1", "Pastilla", precio=10)
        self.cable = crear_producto("CA-1", "Cable", sistema="Transmisión", precio=Decimal("2.50"))

    def generar(self, **datos):
        return borrar_pdf(self, generador.generar(CatalogoGenerado(**datos)))

    def codigos(self, **datos):
        return {p.codigo for p in generador.productos_para(CatalogoGenerado(**datos))}


class QueLleva(PruebaOpciones):
    def test_novedades_de_los_dias_que_se_elijan(self):
        Producto.objects.filter(pk=self.cable.pk).update(fecha_alta=timezone.localdate() - timedelta(days=45))
        self.assertEqual(self.codigos(tipo="novedades"), {"FR-1"})
        self.assertEqual(self.codigos(tipo="novedades", opciones={"dias": 60}), {"FR-1", "CA-1"})

    def test_partes_y_marca(self):
        frenos = Sistema.objects.get(nombre="Frenos").pk
        marca = Marca.objects.create(nombre="Una")
        self.assertEqual(self.codigos(tipo="seleccion", opciones={"partes": [frenos]}), {"FR-1"})
        self.assertEqual(self.codigos(tipo="seleccion", opciones={"partes": [frenos], "marca": marca.pk}), set())
        self.assertEqual(self.codigos(tipo="seleccion", opciones={"partes": []}), set())

    def test_los_sacados_no_se_avisan_como_faltantes(self):
        c = self.generar(opciones={"sacados": [self.cable.pk]})
        self.assertEqual([i.codigo for i in c.items.all()], ["FR-1"])
        self.assertFalse(alertas.estado(c).desactualizado)


class Precios(PruebaOpciones):
    def test_con_ajuste_no_toca_el_inventario_ni_queda_viejo(self):
        c = self.generar(opciones={"precios": "ajuste", "ajuste": 15})
        self.assertEqual({i.codigo: i.precio for i in c.items.all()}, {"FR-1": Decimal("11.50"), "CA-1": Decimal("2.88")})
        self.freno.refresh_from_db()
        self.assertEqual(self.freno.precio, 10)
        self.assertFalse(alertas.estado(c).desactualizado)
        Producto.objects.filter(pk=self.freno.pk).update(precio=20)
        self.assertIn("23,00", alertas.estado(c).cambios[0].motivo)

    def test_sin_precios_no_aparece_ninguno(self):
        grupo = GrupoVersiones.objects.create(nombre="Con versiones")
        crear_producto("FR-2", "Una", precio=33, grupo=grupo, version="A")
        DisenoCatalogo.obtener()
        DisenoCatalogo.objects.update(whatsapp="59899123456")
        c = self.generar(opciones={"precios": "sin"})
        cuerpo = self.impresora.html.split("<body", 1)[1]
        for texto in ("US$", "US%24", "IVA", 'class="precio'):
            self.assertNotIn(texto, cuerpo.replace('<td class="precio-version"></td>', ""))
        self.assertFalse(alertas.estado(c).desactualizado)


class Paginas(PruebaOpciones):
    def tipos(self, **datos):
        c = CatalogoGenerado(**datos)
        return [p.tipo for p in generador.armar_paginas(c, generador.productos_para(c))[0]]

    def test_como_siempre_si_no_se_elige_nada(self):
        self.assertEqual(self.tipos(), ["portada", "indice", "apertura", "productos", "apertura", "productos"])
        self.assertEqual(self.tipos(tipo="novedades"), ["portada", "productos"])

    def test_sin_portada_indice_ni_aperturas(self):
        nada = {"portada": False, "indice": False, "aperturas": False}
        self.assertEqual(self.tipos(opciones=nada), ["productos", "productos"])
        self.generar(opciones=nada)
        self.assertNotIn('href="#', self.impresora.html)

    def test_todo_link_interno_tiene_a_donde_ir(self):
        for tipo in ("completo", "novedades"):
            for indice in (True, False):
                for aperturas in (True, False):
                    with self.subTest(tipo=tipo, indice=indice, aperturas=aperturas):
                        self.generar(tipo=tipo, opciones={"indice": indice, "aperturas": aperturas})
                        links = set(re.findall(r'href="#([\w-]+)"', self.impresora.html))
                        ids = re.findall(r' id="([\w-]+)"', self.impresora.html)
                        self.assertEqual(len(ids), len(set(ids)))
                        self.assertLessEqual(links, set(ids))
                        self.assertEqual("indice" in links, indice)


class Diseno(PruebaOpciones):
    def test_se_guarda_y_otro_lo_puede_usar(self):
        DisenoCatalogo.obtener()
        DisenoCatalogo.objects.update(color_principal="#0b5f8d", nombre_negocio="Antes")
        viejo = self.generar()
        DisenoCatalogo.objects.update(color_principal="#2f6b3a", nombre_negocio="Ahora")
        self.generar(diseno=CatalogoGenerado.objects.get(pk=viejo.pk).diseno)
        self.assertIn("--principal: #0b5f8d", self.impresora.html.replace("--principal:#", "--principal: #"))
        self.assertIn("Ahora", self.impresora.html)  # el nombre es siempre el de ahora
        self.assertEqual(DisenoCatalogo.obtener().color_principal, "#2f6b3a")

    def test_aguanta_que_falte_una_imagen(self):
        guardado = disenos.foto(DisenoCatalogo.obtener()) | {"aperturas": [[1, 999]]}
        self.assertEqual(disenos.aplicar(guardado)[1], {})
