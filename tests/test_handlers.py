"""Los handlers nuevos pasan por el puente simulado, con respaldo y diseño."""

from datetime import datetime

import pytest

from krita_assistant_mcp.flujo import ejecutar
from krita_assistant_mcp.respaldos import ErrorRespaldo
from krita_assistant_plugin.catalogo import ESCRITURAS, LECTURAS, SIN_RESPALDO, TODOS
from krita_assistant_plugin.pinceles import PresetAusente
from krita_assistant_plugin.referencias import ErrorReferencia


class Puente:
    def __init__(self, info):
        self.info = info
        self.llamadas = []

    def llamar(self, metodo, params):
        self.llamadas.append((metodo, dict(params)))
        if metodo == "documento.propiedades":
            return self.info
        if metodo == "pincel.listar":
            return {
                "presets": [
                    "c)_Pencil-2",
                    "c)_Pencil-1_Hard",
                    "d)_Ink-3_Gpen",
                    "d)_Ink-2_Fineliner",
                    "b)_Airbrush_Soft",
                    "b)_Basic-5_Size_Opacity",
                    "b)_Basic-5",
                    "b)_Basic-1",
                    "a)_Eraser_Circle",
                    "a)_Eraser_Soft",
                ]
            }
        return {"ok": True, "metodo": metodo, "capa": params.get("capa") or params.get("nombre")}


def _documento(tmp_path, capas=None):
    archivo = tmp_path / "Zarek-saltar.kra"
    archivo.write_bytes(b"kra-original")
    return {
        "archivo": str(archivo),
        "nombre": "Zarek-saltar",
        "capas": capas
        if capas is not None
        else [
            {"nombre": "Tinta", "visible": True, "locked": False, "hijos": []},
            {"nombre": "referencia: pose", "visible": False, "locked": True, "hijos": []},
        ],
    }


def test_una_escritura_respalda_antes_de_llamar_al_puente(tmp_path):
    puente = Puente(_documento(tmp_path))
    momento = datetime(2026, 12, 17, 16, 43, 8)
    resultado = ejecutar(
        "trazo.linea",
        {"puntos": [[0, 0, 0.2], [10, 10, 0.8], [20, 4, 0.4]], "capa": "Tinta", "rol": "tinta"},
        cliente=puente,
        workspace=tmp_path,
        momento=momento,
    )
    assert [nombre for nombre, _params in puente.llamadas] == [
        "documento.propiedades",
        "pincel.listar",
        "trazo.linea",
    ]
    enviados = puente.llamadas[-1][1]
    assert enviados["preset"] == "d)_Ink-3_Gpen"
    assert "rol" not in enviados
    assert enviados["puntos"][1][2] == 0.8
    copia = tmp_path / ".krita-backups" / "Zarek-saltar_2026-12-17_16-43-08.kra"
    assert copia.read_bytes() == b"kra-original"
    assert resultado["respaldo"] == str(copia)


def test_el_preset_del_design_gana_sobre_la_lista_del_rol(tmp_path):
    from krita_assistant_mcp.diseno import crear_o_actualizar

    crear_o_actualizar(
        tmp_path / "Zarek-saltar.design.md",
        {"pinceles": {"tinta": {"preset": "d)_Ink-2_Fineliner"}}},
        workspace=tmp_path,
    )
    puente = Puente(_documento(tmp_path))
    ejecutar(
        "trazo.linea",
        {"puntos": [[0, 0], [4, 4]], "rol": "tinta", "capa": "Tinta"},
        cliente=puente,
        workspace=tmp_path,
        momento=datetime(2026, 12, 17, 16, 44, 0),
    )
    assert puente.llamadas[-1][1]["preset"] == "d)_Ink-2_Fineliner"
    registro = (tmp_path / "Zarek-saltar.design.md").read_text(encoding="utf-8")
    assert "`trazo.linea`" in registro
    assert "capas Tinta" in registro
    assert ".krita-backups" in registro
    assert "YYYY-MM-DD: qué se decidió y por qué." in registro


def test_el_prompt_pisa_al_design(tmp_path):
    from krita_assistant_mcp.diseno import crear_o_actualizar

    crear_o_actualizar(
        tmp_path / "Zarek-saltar.design.md",
        {"pinceles": {"boceto": {"preset": "c)_Pencil-1_Hard"}}},
        workspace=tmp_path,
    )
    puente = Puente(_documento(tmp_path))
    ejecutar(
        "pincel.seleccionar",
        {"rol": "boceto", "preset": "c)_Pencil-2"},
        cliente=puente,
        workspace=tmp_path,
    )
    assert puente.llamadas[-1] == ("pincel.seleccionar", {"preset": "c)_Pencil-2"})


def test_si_el_respaldo_falla_no_se_escribe(tmp_path, monkeypatch):
    puente = Puente(_documento(tmp_path))

    def fallar(*_args, **_kwargs):
        raise OSError("disco lleno")

    monkeypatch.setattr("krita_assistant_mcp.respaldos.shutil.copy2", fallar)
    with pytest.raises(ErrorRespaldo):
        ejecutar("capa.borrar", {"capa": "Tinta"}, cliente=puente, workspace=tmp_path)
    assert [nombre for nombre, _params in puente.llamadas] == ["documento.propiedades"]


def test_exportar_exige_referencias_ocultas_y_bloqueadas(tmp_path):
    puente = Puente(
        _documento(
            tmp_path,
            capas=[{"nombre": "referencia: pose", "visible": True, "locked": True, "hijos": []}],
        )
    )
    with pytest.raises(ErrorReferencia):
        ejecutar("capas.exportar", {"carpeta": "capas"}, cliente=puente, workspace=tmp_path)
    assert "capas.exportar" not in [nombre for nombre, _params in puente.llamadas]

    sano = Puente(_documento(tmp_path))
    ejecutar("hoja.cortar", {"ancho_losa": 32}, cliente=sano, workspace=tmp_path)
    assert sano.llamadas[-1][0] == "hoja.cortar"
    assert list((tmp_path / ".krita-backups").glob("*.kra")) == []


def test_las_lecturas_no_copian_el_kra_y_crear_tampoco(tmp_path):
    info = _documento(tmp_path)
    for metodo, params in (
        ("documento.propiedades", {}),
        ("captura.lienzo", {"tamano_maximo": 256}),
        ("capa.listar", {}),
        ("pincel.listar", {}),
        ("documento.crear", {"ancho": 800, "alto": 600}),
        ("documento.abrir", {"ruta": str(tmp_path / "Zarek-saltar.kra")}),
    ):
        puente = Puente(info)
        ejecutar(metodo, params, cliente=puente, workspace=tmp_path)
        assert puente.llamadas == [(metodo, {k: v for k, v in params.items()})]
    assert list((tmp_path / ".krita-backups").glob("*.kra")) == []


def test_cada_escritura_del_catalogo_pasa_por_el_puente(tmp_path):
    info = _documento(tmp_path)
    vistos = set()
    for metodo in sorted(ESCRITURAS):
        if metodo == "capa.referencia":
            continue
        puente = Puente(info)
        params = {"nombre": "deselect"} if metodo == "accion.listar" else {"capa": "Tinta"}
        ejecutar(metodo, params, cliente=puente, workspace=tmp_path, momento=datetime(2026, 12, 17, 16, 45, 0))
        assert puente.llamadas[0][0] == "documento.propiedades"
        assert puente.llamadas[-1][0] == metodo
        vistos.add(metodo)
    assert vistos == ESCRITURAS - {"capa.referencia"}
    assert set(LECTURAS) <= set(TODOS)
    assert "documento.crear" in SIN_RESPALDO


def test_un_rol_sin_presets_no_llama_al_trazo(tmp_path):
    class SinPinceles(Puente):
        def llamar(self, metodo, params):
            if metodo == "pincel.listar":
                self.llamadas.append((metodo, dict(params)))
                return {"presets": []}
            return super().llamar(metodo, params)

    puente = SinPinceles(_documento(tmp_path))
    with pytest.raises(PresetAusente):
        ejecutar("trazo.linea", {"puntos": [[0, 0], [1, 1]], "rol": "boceto"}, cliente=puente, workspace=tmp_path)
    assert "trazo.linea" not in [nombre for nombre, _params in puente.llamadas]
