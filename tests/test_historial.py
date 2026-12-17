"""Pila de pasos de IA y conteo del historial nativo, sin Qt."""

import pytest

from krita_assistant_plugin.errores import ErrorPuente
from krita_assistant_plugin.historial import cola, pasos_registrados, puede_deshacer
from krita_assistant_plugin.pila import PilaIA


def test_cuenta_pasos_nuevos_y_los_que_empujan_a_los_viejos():
    assert pasos_registrados((1, ["", "base"]), (3, ["", "base", "capa", "trazo"])) == 2
    assert pasos_registrados((2, ["a", "b", "c"]), (2, ["b", "c", "d"])) == 1
    assert pasos_registrados(None, (1, ["", "trazo"])) == 0


def test_no_deshace_si_el_documento_cambio_despues():
    despues = (1, ["", "trazo"])
    assert puede_deshacer(cola(despues), despues)
    assert not puede_deshacer(cola(despues), (2, ["", "trazo", "a mano"]))


def test_la_pila_quita_un_paso_y_conserva_el_trabajo_manual():
    pila = PilaIA()
    antes = (0, ["vacío"])
    despues = (1, ["vacío", "trazo"])
    assert pila.anotar("doc", antes, antes, "nada") == 0
    assert pila.anotar("doc", antes, despues, "trazo en Boceto") == 1
    with pytest.raises(ErrorPuente):
        pila.tomar("doc", (2, ["vacío", "trazo", "a mano"]))
    op = pila.tomar("doc", despues)
    assert op["pasos"] == 1
    assert op["descripcion"] == "trazo en Boceto"
    assert pila.tomar("doc", despues) is None
