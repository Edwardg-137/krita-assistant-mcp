"""Capas de referencia ocultas y bloqueadas."""

import pytest

from krita_assistant_plugin.referencias import (
    ErrorReferencia,
    es_guia,
    es_referencia,
    nombre_referencia,
    preparar,
    validar_exportacion,
)


def test_preparar_marca_prefijo_bloqueo_y_ocultacion():
    capa = preparar("foto de pose")
    assert capa == {
        "nombre": "referencia: foto de pose",
        "locked": True,
        "visible": False,
        "etiqueta": "referencia",
    }
    assert nombre_referencia("referencia: ya marcada") == "referencia: ya marcada"
    assert es_referencia(capa)
    assert es_referencia({"nombre": "Lineart", "etiqueta": "referencia"})
    assert not es_referencia({"nombre": "Lineart", "visible": True, "locked": False})


def test_la_exportacion_rechaza_una_referencia_visible_o_suelta():
    segura = {"nombre": "referencia: foto", "visible": False, "locked": True, "hijos": []}
    normal = {"nombre": "Lineart", "visible": True, "locked": False}
    validar_exportacion([normal, segura])
    with pytest.raises(ErrorReferencia) as visible:
        validar_exportacion([{"nombre": "referencia: foto", "visible": True, "locked": True}])
    assert "referencia: foto" in visible.value.capas
    with pytest.raises(ErrorReferencia):
        validar_exportacion([{"nombre": "referencia: foto", "visible": False, "locked": False}])


def test_la_referencia_anidada_tambien_se_valida():
    arbol = [
        {
            "nombre": "Guías",
            "visible": True,
            "locked": False,
            "hijos": [{"nombre": "referencia: huesos", "visible": False, "locked": False}],
        }
    ]
    with pytest.raises(ErrorReferencia):
        validar_exportacion(arbol)
    arbol[0]["hijos"][0]["locked"] = True
    validar_exportacion(arbol)


def test_la_guia_marcada_se_exige_y_un_grupo_llamado_guias_no():
    assert not es_guia({"nombre": "Guías", "visible": True, "locked": False})
    assert es_guia({"nombre": "guia: huesos", "visible": False, "locked": True})
    assert es_guia({"nombre": "Huesos", "etiqueta": "guía"})
    validar_exportacion([{"nombre": "Guías", "visible": True, "locked": False, "hijos": []}])
    with pytest.raises(ErrorReferencia) as visible:
        validar_exportacion([{"nombre": "guia: huesos", "visible": True, "locked": True}])
    assert "guia: huesos" in visible.value.capas
    with pytest.raises(ErrorReferencia):
        validar_exportacion([{"nombre": "guia: huesos", "visible": False, "locked": False}])
