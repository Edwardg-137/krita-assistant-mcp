"""Roles de pincel por nombre exacto, con desempate y respaldo."""

import pytest

from krita_assistant_plugin.pinceles import (
    RESPALDO,
    PresetAmbiguo,
    PresetAusente,
    buscar_preset,
    coincidencias_parciales,
    resolver_rol,
)

INSTALADOS = [
    "b)_Basic-5",
    "b)_Basic-5_Size_Opacity",
    "b)_Basic-1",
    "c)_Pencil-2",
    "c)_Pencil-1_Hard",
    "d)_Ink-3_Gpen",
    "d)_Ink-2_Fineliner",
    "b)_Airbrush_Soft",
    "a)_Eraser_Circle",
    "a)_Eraser_Soft",
]


def test_cada_rol_elige_el_primer_nombre_exacto():
    assert resolver_rol("boceto", INSTALADOS) == "c)_Pencil-2"
    assert resolver_rol("tinta", INSTALADOS) == "d)_Ink-3_Gpen"
    assert resolver_rol("relleno", INSTALADOS) == "b)_Basic-1"
    assert resolver_rol("sombra", INSTALADOS) == "b)_Airbrush_Soft"
    assert resolver_rol("detalle", INSTALADOS) == "b)_Basic-5_Size_Opacity"
    assert resolver_rol("borrador", INSTALADOS) == "a)_Eraser_Circle"


def test_basic_5_es_ambiguo_y_el_rol_no_lo_usa_como_fragmento():
    assert coincidencias_parciales("Basic-5", INSTALADOS) == ["b)_Basic-5", "b)_Basic-5_Size_Opacity"]
    with pytest.raises(PresetAmbiguo) as error:
        buscar_preset("Basic-5", INSTALADOS)
    assert "b)_Basic-5_Size_Opacity" in error.value.coincidencias
    # Sin el nombre largo, detalle no se queda con el Basic-5 corto: cae al respaldo.
    assert resolver_rol("detalle", ["b)_Basic-5", RESPALDO]) == RESPALDO


def test_el_preset_pedido_gana_si_esta_instalado_con_ese_nombre():
    assert resolver_rol("tinta", INSTALADOS, preset_pedido="d)_Ink-2_Fineliner") == "d)_Ink-2_Fineliner"
    assert resolver_rol("sombra", INSTALADOS, preset_pedido="c)_Pencil-2") == "c)_Pencil-2"


def test_un_pedido_inexistente_no_hace_coincidencia_parcial():
    assert resolver_rol("tinta", ["b)_Basic-5", "b)_Basic-5_Size_Opacity", RESPALDO], preset_pedido="Basic-5") == RESPALDO


def test_respaldo_final_cuando_falta_el_paquete():
    assert resolver_rol("boceto", [RESPALDO]) == RESPALDO
    assert resolver_rol("sombra", [RESPALDO]) == RESPALDO
    assert resolver_rol("borrador", ["a)_Eraser_Soft", RESPALDO]) == "a)_Eraser_Soft"
    with pytest.raises(PresetAusente):
        resolver_rol("relleno", ["c)_Pencil-2"])


def test_el_segundo_nombre_de_la_lista_si_falta_el_primero():
    assert resolver_rol("boceto", ["c)_Pencil-1_Hard", RESPALDO]) == "c)_Pencil-1_Hard"
    assert resolver_rol("tinta", ["d)_Ink-2_Fineliner", RESPALDO]) == "d)_Ink-2_Fineliner"
