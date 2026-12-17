"""Catálogo de las 59 operaciones y el texto del complemento, sin abrir Krita."""

from pathlib import Path

from krita_assistant_plugin.catalogo import (
    ACABADO,
    ESCRITURAS,
    EXTRAS,
    EXPORTACIONES,
    LECTURAS,
    NUCLEO,
    SIN_RESPALDO,
    TODOS,
    nombre_herramienta,
    requiere_respaldo,
    valida_referencias,
)

RAIZ = Path(__file__).resolve().parents[1]


def test_el_catalogo_suma_59_sin_repetir():
    assert len(NUCLEO) == 40
    assert len(EXTRAS) == 12
    assert len(ACABADO) == 7
    assert len(TODOS) == 59
    assert len(set(TODOS)) == 59
    assert LECTURAS | SIN_RESPALDO | EXPORTACIONES | (ESCRITURAS - {"capa.referencia"}) == set(TODOS)


def test_el_plugin_implementa_cada_metodo():
    texto = "\n".join(
        (RAIZ / "plugin" / "pykrita" / "krita_assistant_plugin" / nombre).read_text(encoding="utf-8")
        for nombre in ("comandos.py", "ops.py")
    )
    for metodo in TODOS:
        assert '"%s"' % metodo in texto
    assert "capa.referencia" in texto
    assert "genai" not in texto.lower()
    assert "providers" not in texto.lower()


def test_respaldo_y_referencias_segun_el_tipo_de_comando():
    assert requiere_respaldo("trazo.linea", {})
    assert requiere_respaldo("accion.listar", {"nombre": "deselect"})
    assert not requiere_respaldo("accion.listar", {})
    assert not requiere_respaldo("documento.crear", {})
    assert not requiere_respaldo("captura.lienzo", {})
    assert not requiere_respaldo("capas.exportar", {})
    assert valida_referencias("capas.exportar")
    assert valida_referencias("hoja.cortar")
    assert not valida_referencias("trazo.linea")
    assert nombre_herramienta("trazo.linea") == "krita_trazo_linea"
