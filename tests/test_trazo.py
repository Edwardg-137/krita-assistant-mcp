"""Validación de krita_pintar_trazo. No abre un socket si los argumentos fallan."""

import pytest

from krita_assistant_mcp import servidor
from krita_assistant_plugin.validacion import TrazoInvalido, validar_captura, validar_trazo


def _puntos():
    return [[0, 0], [10, 20], [30, 5]]


def test_trazo_valido_normaliza():
    datos = validar_trazo({"puntos": _puntos(), "color": "#abc", "tamano": 12, "opacidad": 0.5})
    assert datos["nombre_capa"] == "Boceto"
    assert datos["puntos"] == _puntos()
    assert datos["incluir_captura"] is True
    assert datos["tamano"] == 12


def test_rechaza_argumentos_de_trazo():
    with pytest.raises(TrazoInvalido):
        validar_trazo({"puntos": [[0, 0]]})
    with pytest.raises(TrazoInvalido):
        validar_trazo({"puntos": [[0, 0, 0.5], [1, 1, 1]]})
    with pytest.raises(TrazoInvalido):
        validar_trazo({"puntos": [["a", 1], [2, 3]]})
    with pytest.raises(TrazoInvalido):
        validar_trazo({"puntos": _puntos(), "color": "negro"})
    with pytest.raises(TrazoInvalido):
        validar_trazo({"puntos": _puntos(), "opacidad": 2})
    with pytest.raises(TrazoInvalido):
        validar_trazo({"puntos": _puntos(), "tamano": 0})
    with pytest.raises(TrazoInvalido):
        validar_trazo({"puntos": _puntos(), "nombre_capa": "../Boceto"})
    with pytest.raises(TrazoInvalido):
        validar_trazo({"puntos": [[float("nan"), 0], [1, 1]]})


def test_la_herramienta_no_conecta_si_el_trazo_es_invalido(monkeypatch):
    def no_conectar():
        raise AssertionError("no debía abrir el socket")

    monkeypatch.setattr(servidor, "_cliente", no_conectar)
    with pytest.raises(TrazoInvalido):
        servidor.pintar_trazo([[0, 0]])


def test_captura_rechaza_origen_y_tamano():
    assert validar_captura("capa", 256) == ("capa", 256)
    with pytest.raises(ValueError):
        validar_captura("lienzo", 256)
    with pytest.raises(ValueError):
        validar_captura("documento", 8)
