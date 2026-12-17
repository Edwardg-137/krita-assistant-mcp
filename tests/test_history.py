"""Un paintLine de varios tramos se deshace de un golpe."""

from krita_assistant_plugin.history import pendiente, registrar
from krita_assistant_plugin.pila import PilaIA


def test_paintline_cuenta_cada_tramo_y_se_deshace_entero(monkeypatch):
    pila = PilaIA()
    monkeypatch.setattr("krita_assistant_plugin.history.PILA", pila)
    antes = (0, ["base"])
    despues = (4, ["base", "tramo", "tramo", "tramo", "tramo"])
    info = registrar("doc", antes, despues, "trazo.linea")
    assert info["pasos_nativos"] == 4
    assert info["comando"] == "trazo.linea"
    op = pendiente("doc", despues)
    assert op["pasos"] == 4
    assert op["descripcion"] == "trazo.linea"
    assert pendiente("doc", despues) is None


def test_el_comando_siguiente_no_se_lleva_el_anterior(monkeypatch):
    pila = PilaIA()
    monkeypatch.setattr("krita_assistant_plugin.history.PILA", pila)
    registrar("doc", (0, ["base"]), (1, ["base", "capa"]), "capa.crear_raster")
    registrar("doc", (1, ["base", "capa"]), (3, ["base", "capa", "tinta", "tinta"]), "trazo.tinta")
    ultimo = pendiente("doc", (3, ["base", "capa", "tinta", "tinta"]))
    assert ultimo["pasos"] == 2
    assert ultimo["descripcion"] == "trazo.tinta"
    previo = pendiente("doc", (1, ["base", "capa"]))
    assert previo["descripcion"] == "capa.crear_raster"
    assert previo["pasos"] == 1


def test_sin_pasos_nativos_no_entra_en_la_pila(monkeypatch):
    pila = PilaIA()
    monkeypatch.setattr("krita_assistant_plugin.history.PILA", pila)
    assert registrar("doc", (1, ["base"]), (1, ["base"]), "pincel.tamano")["pasos_nativos"] == 0
    assert pendiente("doc", (1, ["base"])) is None
