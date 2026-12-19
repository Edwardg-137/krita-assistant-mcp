"""Bugs del piloto y las capacidades de trazo, forma y anatomía."""

from datetime import datetime

import pytest

from krita_assistant_mcp.anatomia import (
    GRUPOS_HUESOS,
    GRUPOS_VOLUMENES,
    ErrorAnatomia,
    svg_huesos,
    svg_volumenes,
    validar_huesos,
    validar_volumenes,
)
from krita_assistant_mcp.animar import animar_estado, animar_iniciar, reiniciar_animar
from krita_assistant_mcp.ciclo import ejecutar_etapa
from krita_assistant_mcp.curvas import aplicar_taper, catmull_rom, chaikin, preparar_puntos
from krita_assistant_mcp.diseno import crear_o_actualizar, leer
from krita_assistant_mcp.etapas import ErrorEtapa, normalizar_presion, obtener, render_prompt, resolver
from krita_assistant_mcp.exportar import elegir_encoder, rutas_krita
from krita_assistant_mcp.herramientas import design_crear_o_actualizar, design_leer
from krita_assistant_plugin.documento_info import datos_tiempo
from krita_assistant_plugin.historial import puede_deshacer
from krita_assistant_plugin.pila import PilaIA
from krita_assistant_plugin.pinceles import resolver_rol
from mcp.server.mcpserver.exceptions import ToolError

MOMENTO = datetime(2026, 12, 18, 12, 0, 0)
PUNTOS = [[10, 10, 0.2], [40, 80, 0.9], [70, 20, 0.4]]
VIVOS = [
    "c) Pencil-2",
    "d) Ink-3 Gpen",
    "b) Basic-1",
    "b) Airbrush Soft",
    "b) Basic-5 Size Opacity",
    "a) Eraser Circle",
]


class Puente:
    def __init__(self, info):
        self.info = info
        self.llamadas = []

    def llamar(self, metodo, params):
        self.llamadas.append((metodo, dict(params)))
        if metodo == "documento.propiedades":
            return self.info
        if metodo == "pincel.listar":
            return {"presets": list(VIVOS)}
        if metodo == "documento.guardar":
            return {"ruta": self.info["archivo"]}
        return {"ok": True}


def _documento(tmp_path, capas=None):
    archivo = tmp_path / "Zarek.kra"
    archivo.write_bytes(b"kra")
    return {
        "archivo": str(archivo),
        "nombre": "Zarek",
        "ancho": 400,
        "alto": 600,
        "capas": capas
        if capas is not None
        else [{"nombre": "Fondo", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []}],
    }


def _metodos(puente):
    return [nombre for nombre, _params in puente.llamadas]


def test_los_presets_con_espacio_de_krita_535_resuelven_el_rol():
    assert resolver_rol("boceto", VIVOS) == "c) Pencil-2"
    assert resolver_rol("lineart", VIVOS) == "d) Ink-3 Gpen"
    assert resolver_rol("tinta", VIVOS, preset_pedido="d)_Ink-3_Gpen") == "d) Ink-3 Gpen"
    assert resolver_rol("color", VIVOS) == "b) Basic-1"
    assert resolver_rol("relleno", VIVOS) == "b) Basic-1"
    assert resolver_rol("sombras", VIVOS) == "b) Airbrush Soft"
    assert resolver_rol("detalles", VIVOS) == "b) Basic-5 Size Opacity"
    assert resolver_rol("goma", VIVOS) == "a) Eraser Circle"


def test_la_presion_acepta_tilde_y_se_guarda_sin_acento(tmp_path):
    assert normalizar_presion("sí") is True
    assert normalizar_presion("SÍ") is True
    assert normalizar_presion("si") is True
    assert normalizar_presion("no") is False
    assert normalizar_presion("NO") is False
    assert normalizar_presion(True) is True
    assert normalizar_presion(False) is False
    trabajo = tmp_path / "Zarek.design.md"
    crear_o_actualizar(trabajo, workspace=tmp_path)
    ejecutar_etapa(
        "lineart",
        ruta=trabajo,
        presion="sí",
        puntos=PUNTOS,
        cliente=Puente(_documento(tmp_path)),
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert resolver("lineart", ruta=trabajo, workspace=tmp_path)["presion"] is True
    assert "sí" not in trabajo.read_text(encoding="utf-8").split("## Etapas", 1)[1]


def test_un_relleno_no_hereda_paintline(tmp_path):
    trabajo = tmp_path / "Zarek.design.md"
    crear_o_actualizar(trabajo, workspace=tmp_path)
    texto = trabajo.read_text(encoding="utf-8")
    trabajo.write_text(
        texto.rstrip()
        + "\n## Etapas\n| etapa | capa | trazo | rol | presión |\n| :--- | :--- | :--- | :--- | :--- |\n"
        "| color | paintlayer | paintLine | relleno | sí |\n",
        encoding="utf-8",
    )
    puente = Puente(
        _documento(
            tmp_path,
            capas=[{"nombre": "Lineart", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []}],
        )
    )
    ejecutar_etapa(
        "color",
        ruta=trabajo,
        color="#C68642",
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert "trazo.linea" not in _metodos(puente)
    assert "forma.rellenar" in _metodos(puente)


def test_el_error_de_la_herramienta_llega_en_espanol(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ToolError) as exc:
        design_leer("no-existe.design.md")
    assert "no-existe.design.md" in str(exc.value) or "design" in str(exc.value).lower()
    assert str(exc.value)


def test_una_ruta_absoluta_se_lee_fuera_del_cwd(tmp_path, monkeypatch):
    trabajo = tmp_path / "obra.design.md"
    crear_o_actualizar(trabajo, {"titulo": "Obra lejos"}, workspace=tmp_path)
    otro = tmp_path / "otro"
    otro.mkdir()
    monkeypatch.chdir(otro)
    assert "Obra lejos" in design_leer(str(trabajo))


def test_la_paleta_se_guarda_y_el_master_no_cambia(tmp_path):
    master = tmp_path / "master-zarek.design.md"
    crear_o_actualizar(master, {"titulo": "Zarek", "estilo": "Línea fina."}, workspace=tmp_path)
    antes = master.read_bytes()
    trabajo = tmp_path / "Zarek.design.md"
    design_crear_o_actualizar(
        str(trabajo),
        master="master-zarek.design.md",
        paleta={"piel": "#C68642", "sombra": "#4A3728"},
    )
    # El cwd del test no es tmp_path: la ruta absoluta tiene que bastar.
    texto = trabajo.read_text(encoding="utf-8")
    assert "#C68642" in texto
    assert "#4A3728" in texto
    assert master.read_bytes() == antes
    assert leer(trabajo, tmp_path)["paleta"]


def test_idea_sobre_el_master_no_escribe_el_registro(tmp_path):
    master = tmp_path / "master-zarek.design.md"
    crear_o_actualizar(master, {"titulo": "Zarek"}, workspace=tmp_path)
    antes = master.read_text(encoding="utf-8")
    ejecutar_etapa(
        "idea",
        ruta=master,
        indicacion="ficha",
        cliente=Puente(_documento(tmp_path)),
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert "`/idea`:" not in master.read_text(encoding="utf-8")
    assert master.read_text(encoding="utf-8") == antes


def test_una_etapa_hace_un_solo_respaldo_guarda_y_anota_capas(tmp_path):
    trabajo = tmp_path / "Zarek.design.md"
    crear_o_actualizar(trabajo, workspace=tmp_path)
    puente = Puente(_documento(tmp_path))
    resultado = ejecutar_etapa(
        "lineart",
        ruta=trabajo,
        trazos=[
            {"puntos": [[0, 0], [10, 30], [40, 10], [70, 40]], "curva": True, "presion": "taper", "color": "#111111"},
            {"tipo": "poligono", "puntos": [[0, 0], [40, 0], [40, 20], [0, 20]], "color": "#222222"},
        ],
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert _metodos(puente).count("documento.guardar") == 1
    assert len(list((tmp_path / ".krita-backups").glob("*.kra"))) == 1
    assert resultado["guardado"]
    lote = next(params for metodo, params in puente.llamadas if metodo == "trazo.lote")
    assert lote["trazos"][0]["tipo"] == "linea"
    assert len(lote["trazos"][0]["puntos"]) > 4
    assert lote["trazos"][0]["puntos"][0][2] < lote["trazos"][0]["puntos"][len(lote["trazos"][0]["puntos"]) // 2][2]
    assert lote["trazos"][1]["tipo"] == "poligono"
    assert "Lineart" in trabajo.read_text(encoding="utf-8").split("## Capas", 1)[1]


def test_el_color_nuevo_no_tapa_al_anterior_ni_sube_sobre_lineart(tmp_path):
    info = _documento(
        tmp_path,
        capas=[{"nombre": "Lineart", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []}],
    )
    puente = Puente(info)
    ejecutar_etapa(
        "color",
        zonas=[
            {"nombre": "Piel", "color": "#C68642"},
            {"nombre": "Barba", "color": "#4A3728"},
            {"nombre": "Luz", "color": "#F2D2B6", "orden": "encima"},
        ],
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    movimientos = [params for metodo, params in puente.llamadas if metodo == "capa.mover"]
    assert movimientos[0] == {"capa": "Color Piel", "debajo_de": "Lineart"}
    assert movimientos[1]["capa"] == "Color Barba"
    assert movimientos[1]["debajo_de"] == "Color Piel"
    assert movimientos[2]["capa"] == "Color Luz"
    assert movimientos[2]["debajo_de"] == "Lineart"


def test_el_deshacer_no_se_come_trazos_previos_ni_falla_por_la_ventana(tmp_path):
    pila = PilaIA()
    antes = (0, ["abrir"])
    despues = (20, ["abrir"] + ["pintar"] * 20)
    assert pila.anotar("doc", antes, despues, "trazo.linea", pasos_emitidos=1) == 1
    assert pila._ops[-1]["pasos"] == 1
    assert puede_deshacer(["viejo"] * 6, (5, ["otro"] * 8), indice_guardado=5) is True


def test_ffmpeg_elige_encoder_y_busca_en_f(tmp_path):
    assert elegir_encoder(" V....D libx264\n V....D libopenh264\n", "mp4") == "libx264"
    assert elegir_encoder(" V....D libopenh264\n V....D mpeg4\n", "mp4") == "libopenh264"
    assert elegir_encoder("", "mp4") == "libx264"
    assert any(str(ruta).startswith("F:\\") and str(ruta).endswith("ffmpeg.exe") for ruta in rutas_krita())


def test_la_sesion_de_animar_vuelve_desde_el_disco(tmp_path):
    reiniciar_animar()
    try:
        primera = animar_iniciar(
            etapas=["timing"],
            fps=8,
            cliente=Puente(_documento(tmp_path)),
            workspace=tmp_path,
            momento=MOMENTO,
        )
        token = primera["approval_token"]
        reiniciar_animar()
        assert animar_estado()["estado"] == "sin_sesion"
        estado = animar_estado(workspace=tmp_path)
        assert estado["estado"] == "esperando_aprobacion"
        assert estado["approval_token"] == token
        assert (tmp_path / "sesion.animar.json").is_file()
    finally:
        reiniciar_animar()


def test_propiedades_incluyen_fps():
    class _Doc:
        def framesPerSecond(self):
            return 12

        def fullClipRangeStartTime(self):
            return 0

        def fullClipRangeEndTime(self):
            return 24

    assert datos_tiempo(_Doc()) == {"fps": 12, "inicio": 0, "fin": 24}


def test_las_curvas_suavizan_y_el_taper_entra_y_sale():
    base = [[0, 0], [10, 20], [30, 0], [50, 25]]
    suave = catmull_rom(base, muestras=4)
    assert len(suave) > len(base)
    assert suave[0][0] == pytest.approx(0)
    assert len(chaikin(base)) > len(base)
    bezier = preparar_puntos(base, curva="bezier")
    assert len(bezier) > len(base)
    taper = aplicar_taper([[0, 0], [10, 0], [20, 0], [30, 0], [40, 0]])
    assert taper[0][2] < taper[2][2]
    assert taper[-1][2] < taper[2][2]
    assert preparar_puntos(PUNTOS)[1][2] == pytest.approx(0.9)


def test_el_rig_humano_esta_completo_y_un_svg_simple_sigue_valiendo(tmp_path):
    huesos = svg_huesos()
    validar_huesos(huesos)
    for grupo in GRUPOS_HUESOS:
        assert 'id="%s"' % grupo in huesos
    volumenes = svg_volumenes()
    validar_volumenes(volumenes)
    for grupo in GRUPOS_VOLUMENES:
        assert 'id="%s"' % grupo in volumenes
    with pytest.raises(ErrorAnatomia):
        validar_huesos("<svg><line /></svg>")
    puente = Puente(_documento(tmp_path))
    ejecutar_etapa(
        "huesos",
        anatomia={"cabezas": 7.2},
        sujeto="personaje humano",
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    svg = next(params["svg"] for metodo, params in puente.llamadas if metodo == "vector.anadir")
    validar_huesos(svg)
    with pytest.raises(ErrorEtapa):
        ejecutar_etapa(
            "huesos",
            svg="<svg></svg>",
            anatomia="humano",
            cliente=Puente(_documento(tmp_path)),
            workspace=tmp_path,
            momento=datetime(2026, 12, 18, 12, 1, 0),
        )
    guia = render_prompt(obtener("huesos"), "cazador")
    assert "contrapposto" in guia
    assert "clavícula" in guia
    assert "elipse" in render_prompt(obtener("volumenes"), "maniquí")