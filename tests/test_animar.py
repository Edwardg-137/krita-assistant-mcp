"""Animación cuadro a cuadro y la pausa de /animar."""

import asyncio
from datetime import datetime

import pytest

from krita_assistant_mcp.animacion import calcular_espaciado, exposicion_de
from krita_assistant_mcp.animar import (
    ErrorAnimar,
    animar_avanzar,
    animar_cancelar,
    animar_estado,
    animar_iniciar,
    reiniciar_animar,
)
from krita_assistant_mcp.ciclo import ejecutar_etapa
from krita_assistant_mcp.diseno import crear_o_actualizar
from krita_assistant_mcp.etapas import COMANDOS, ErrorEtapa, resolver
from krita_assistant_mcp.flujo import ejecutar
from krita_assistant_mcp.servidor import mcp

MOMENTO = datetime(2026, 12, 17, 19, 0, 0)
PUNTOS = [[10, 10, 0.2], [40, 80, 0.9], [70, 20, 0.4]]
PUNTOS_B = [[12, 30, 0.4], [48, 10, 0.8], [20, 70, 0.3]]


@pytest.fixture(autouse=True)
def _sesion_limpia():
    reiniciar_animar()
    yield
    reiniciar_animar()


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
                    "d)_Ink-3_Gpen",
                    "b)_Basic-1",
                ]
            }
        return {"ok": True, "metodo": metodo}


def _documento(tmp_path, capas=None, archivo=True):
    info = {
        "nombre": "Zarek-saltar",
        "ancho": 320,
        "alto": 180,
        "capas": capas
        if capas is not None
        else [{"nombre": "Fondo", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []}],
    }
    if archivo:
        ruta = tmp_path / "Zarek-saltar.kra"
        ruta.write_bytes(b"kra-original")
        info["archivo"] = str(ruta)
    return info


def _metodos(puente):
    return [nombre for nombre, _params in puente.llamadas]


def _texto_prompt(resultado) -> str:
    partes = []
    for mensaje in resultado.messages:
        content = mensaje.get("content") if isinstance(mensaje, dict) else mensaje.content
        bloques = content if isinstance(content, list) else [content]
        for bloque in bloques:
            if isinstance(bloque, str):
                partes.append(bloque)
            elif isinstance(bloque, dict):
                partes.append(bloque.get("text") or "")
            else:
                partes.append(getattr(bloque, "text", "") or "")
    return "\n".join(partes)


def test_los_quince_prompts_dejan_escrito_el_contrato():
    async def leer():
        prompts = await mcp.list_prompts()
        textos = {}
        for prompt in prompts:
            render = await mcp.get_prompt(prompt.name, {"indicacion": "el salto de Zarek"})
            textos[prompt.name] = _texto_prompt(render)
        return [prompt.name for prompt in prompts], textos

    nombres, textos = asyncio.run(leer())
    assert nombres == list(COMANDOS)
    assert len(nombres) == 15
    for nombre in (
        "idea",
        "boceto",
        "huesos",
        "volumenes",
        "lineart",
        "color",
        "sombras",
        "detalles",
        "poses-clave",
        "transicion",
        "timing",
        "limpieza",
        "exportar",
        "revisar",
        "animar",
    ):
        assert "el salto de Zarek" in textos[nombre]
        assert "referencia:" in textos[nombre]
    poses = textos["poses-clave"]
    assert "paintPath" in poses
    assert "papel cebolla" in poses
    assert "Rellenar intermedios." in poses
    assert "no inventes" in poses or "no pongas un defecto" in poses
    transicion = textos["transicion"]
    assert "preparar" in transicion
    assert "Alterar las poses clave aprobadas sin pedirlo." in transicion
    timing = textos["timing"]
    assert "en 1s" in timing
    assert "en 2s" in timing
    assert "smear" in timing
    assert "Redibujar poses." in timing
    assert "sin respaldo" in timing
    limpieza = textos["limpieza"]
    assert "paintLine" in limpieza
    assert "tinta" in limpieza
    assert "Borrar las capas de boceto o de poses clave." in limpieza
    exportar = textos["exportar"]
    assert "spritesheet" in exportar
    assert "ffmpeg" in exportar
    assert "MP4" in exportar
    assert "Sobrescribir el .kra." in exportar
    assert "guia:" in exportar
    animar = textos["animar"]
    assert "esperando_aprobacion" in animar
    assert "approval_token" in animar
    assert "animar_iniciar" in animar
    assert "animar_avanzar" in animar
    assert "animar_cancelar" in animar
    assert "Saltarse la pausa entre etapas." in animar


def test_resolver_de_animacion_no_fuerza_fps_ni_vector():
    assert resolver("poses-clave")["capa"] == "paintlayer"
    assert resolver("poses-clave")["trazo"] == "paintPath"
    assert resolver("poses-clave")["presion"] is False
    assert resolver("transicion")["trazo"] == "paintPath"
    assert resolver("limpieza")["trazo"] == "paintLine"
    assert resolver("limpieza")["rol"] == "tinta"
    assert resolver("limpieza")["presion"] is True
    assert resolver("timing")["trazo"] == "ninguno"
    assert resolver("timing", trazo="paintLine")["trazo"] == "paintLine"
    with pytest.raises(ErrorEtapa):
        resolver("poses-clave", capa="vector")
    assert exposicion_de("en 2s") == 2
    assert exposicion_de("en 1s") == 1
    assert exposicion_de(None) is None
    plan = calcular_espaciado([0, 4], exposicion=2)
    assert plan["copias"] == [0, 4]
    assert plan["fin"] == 5
    assert calcular_espaciado([0, 4], exposicion=1)["copias"] == []


def test_poses_clave_dibuja_extremos_con_cebolla_y_sin_intermedios(tmp_path):
    crear_o_actualizar(tmp_path / "Zarek-saltar.design.md", workspace=tmp_path)
    puente = Puente(_documento(tmp_path))
    ejecutar_etapa(
        "poses-clave",
        fotogramas=[
            {"fotograma": 0, "puntos": PUNTOS},
            {"fotograma": 8, "puntos": PUNTOS_B},
        ],
        indicacion="salto en dos extremos",
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert "animacion.fps" not in _metodos(puente)
    assert "capa.borrar" not in _metodos(puente)
    assert "capas.exportar" not in _metodos(puente)
    assert "trazo.linea" not in _metodos(puente)
    claves = [params["fotograma"] for metodo, params in puente.llamadas if metodo == "animacion.clave"]
    assert claves == [0, 8]
    assert all(params["accion"] == "insertar" for metodo, params in puente.llamadas if metodo == "animacion.clave")
    pintados = [params["nombre_capa"] for metodo, params in puente.llamadas if metodo == "trazo.pintar"]
    assert pintados == ["Poses clave", "Poses clave"]
    assert ("animacion.cebolla", {"activo": True}) in puente.llamadas
    assert _metodos(puente)[-1] == "documento.guardar"
    assert _metodos(puente).index("captura.lienzo") < _metodos(puente).index("trazo.pintar")
    preset = next(params["preset"] for metodo, params in puente.llamadas if metodo == "trazo.pintar")
    assert preset == "c)_Pencil-2"
    assert (tmp_path / ".krita-backups" / "Zarek-saltar_2026-12-17_19-00-00.kra").read_bytes() == b"kra-original"
    assert "`/poses-clave`:" in (tmp_path / "Zarek-saltar.design.md").read_text(encoding="utf-8")


def test_el_fps_del_prompt_manda_sobre_el_diseno_y_no_hay_defecto(tmp_path):
    trabajo = tmp_path / "Zarek-saltar.design.md"
    crear_o_actualizar(trabajo, {"fps": "8 fps, 24 fotogramas"}, workspace=tmp_path)
    desde_diseno = Puente(_documento(tmp_path))
    ejecutar_etapa(
        "timing",
        fotogramas=[0, 4],
        cliente=desde_diseno,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert next(params for metodo, params in desde_diseno.llamadas if metodo == "animacion.fps") == {"fps": 8}
    assert "trazo.pintar" not in _metodos(desde_diseno)
    assert "trazo.linea" not in _metodos(desde_diseno)

    con_prompt = Puente(_documento(tmp_path))
    ejecutar_etapa(
        "timing",
        fps=15,
        fotogramas=[0, 4],
        cliente=con_prompt,
        workspace=tmp_path,
        momento=datetime(2026, 12, 17, 19, 1, 0),
    )
    assert next(params for metodo, params in con_prompt.llamadas if metodo == "animacion.fps") == {"fps": 15}

    crear_o_actualizar(tmp_path / "Zarek-quieto.design.md", workspace=tmp_path)
    info = _documento(tmp_path)
    info["archivo"] = str(tmp_path / "Zarek-quieto.kra")
    (tmp_path / "Zarek-quieto.kra").write_bytes(b"kra")
    sin_fps = Puente(info)
    ejecutar_etapa(
        "timing",
        ruta=tmp_path / "Zarek-quieto.design.md",
        cliente=sin_fps,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert "animacion.fps" not in _metodos(sin_fps)


def test_transicion_prepara_o_dibuja_sin_tocar_las_claves(tmp_path):
    info = _documento(tmp_path)
    with pytest.raises(ErrorEtapa):
        ejecutar_etapa(
            "transicion",
            fotogramas=[{"fotograma": 0, "puntos": PUNTOS}],
            claves=[0, 8],
            cliente=Puente(info),
            workspace=tmp_path,
            momento=MOMENTO,
        )
    assert list((tmp_path / ".krita-backups").glob("*.kra")) == []

    preparar = Puente(info)
    ejecutar_etapa(
        "transicion",
        modo="preparar",
        fotogramas=[4, 6],
        claves=[0, 8],
        cliente=preparar,
        workspace=tmp_path,
        momento=datetime(2026, 12, 17, 19, 2, 0),
    )
    assert "trazo.pintar" not in _metodos(preparar)
    assert "trazo.linea" not in _metodos(preparar)
    assert [params["fotograma"] for metodo, params in preparar.llamadas if metodo == "animacion.clave"] == [4, 6]
    assert any(metodo == "animacion.cebolla" for metodo, _params in preparar.llamadas)
    assert _metodos(preparar)[-1] == "documento.guardar"
    assert next(params for metodo, params in preparar.llamadas if metodo == "capa.crear_raster")["nombre"] == "Transicion"

    dibujar = Puente(info)
    ejecutar_etapa(
        "transicion",
        modo="dibujar",
        fotogramas=[{"fotograma": 4, "puntos": PUNTOS}],
        claves=[0, 8],
        cliente=dibujar,
        workspace=tmp_path,
        momento=datetime(2026, 12, 17, 19, 3, 0),
    )
    assert next(params for metodo, params in dibujar.llamadas if metodo == "trazo.pintar")["nombre_capa"] == "Transicion"
    assert "Poses clave" not in [
        params.get("nombre_capa") or params.get("capa") or params.get("nombre")
        for _metodo, params in dibujar.llamadas
    ]


def test_timing_espacia_sin_redibujar_y_solo_borra_con_respaldo(tmp_path):
    puente = Puente(_documento(tmp_path))
    ejecutar_etapa(
        "timing",
        ritmo="en 2s",
        fotogramas=[0, 4],
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    copias = [params for metodo, params in puente.llamadas if metodo == "animacion.clave"]
    assert [item["accion"] for item in copias] == ["copiar", "copiar"]
    assert [item["fotograma"] for item in copias] == [0, 4]
    assert "trazo.pintar" not in _metodos(puente)
    assert "capa.borrar" not in _metodos(puente)

    smear = Puente(_documento(tmp_path))
    ejecutar_etapa(
        "timing",
        fotogramas=[0, 4],
        smears=[{"fotograma": 2, "puntos": PUNTOS}],
        cliente=smear,
        workspace=tmp_path,
        momento=datetime(2026, 12, 17, 19, 4, 0),
    )
    assert any(metodo == "trazo.pintar" for metodo, _params in smear.llamadas)
    assert 2 in [params["fotograma"] for metodo, params in smear.llamadas if metodo == "animacion.clave" and params["accion"] == "insertar"]

    with pytest.raises(ErrorEtapa):
        ejecutar_etapa(
            "timing",
            fotogramas=[0, 4],
            smears=[{"fotograma": 0, "puntos": PUNTOS}],
            cliente=Puente(_documento(tmp_path)),
            workspace=tmp_path,
            momento=datetime(2026, 12, 17, 19, 5, 0),
        )

    sin_respaldo = Puente(_documento(tmp_path, archivo=False))
    with pytest.raises(ErrorEtapa):
        ejecutar_etapa(
            "timing",
            borrar_claves=[4],
            cliente=sin_respaldo,
            workspace=tmp_path,
        )
    assert "animacion.clave" not in _metodos(sin_respaldo)

    con_respaldo = Puente(_documento(tmp_path))
    ejecutar_etapa(
        "timing",
        borrar_claves=[4],
        cliente=con_respaldo,
        workspace=tmp_path,
        momento=datetime(2026, 12, 17, 19, 6, 0),
    )
    assert any(params.get("accion") == "borrar" for metodo, params in con_respaldo.llamadas if metodo == "animacion.clave")
    assert (tmp_path / ".krita-backups" / "Zarek-saltar_2026-12-17_19-06-00.kra").is_file()


def test_limpieza_crea_capa_nueva_de_tinta_y_no_borra_el_origen(tmp_path):
    info = _documento(
        tmp_path,
        capas=[
            {"nombre": "Boceto", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []},
            {"nombre": "Poses clave", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []},
        ],
    )
    with pytest.raises(ErrorEtapa):
        ejecutar_etapa(
            "limpieza",
            nombre_capa="Poses clave",
            fotogramas=[{"fotograma": 0, "puntos": PUNTOS}],
            cliente=Puente(info),
            workspace=tmp_path,
        )
    assert list((tmp_path / ".krita-backups").glob("*.kra")) == []

    puente = Puente(info)
    ejecutar_etapa(
        "limpieza",
        fotogramas=[{"fotograma": 0, "puntos": PUNTOS}, {"fotograma": 2, "puntos": PUNTOS_B}],
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert "capa.borrar" not in _metodos(puente)
    assert next(params for metodo, params in puente.llamadas if metodo == "capa.crear_raster")["nombre"] == "Limpieza"
    lineas = [params for metodo, params in puente.llamadas if metodo == "trazo.linea"]
    assert [item["capa"] for item in lineas] == ["Limpieza", "Limpieza"]
    assert lineas[0]["preset"] == "d)_Ink-3_Gpen"
    assert "Boceto" not in [item["capa"] for item in lineas]
    assert "Poses clave" not in [item["capa"] for item in lineas]


def test_la_maquina_de_animar_bloquea_hasta_el_token_y_luego_cierra(tmp_path):
    puente = Puente(_documento(tmp_path))
    primera = animar_iniciar(
        etapas=["timing", "limpieza"],
        fps=12,
        fotogramas=[0, 4],
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert primera["estado"] == "esperando_aprobacion"
    assert primera["etapa_completada"] == "timing"
    assert primera["etapa_siguiente"] == "limpieza"
    token = primera["approval_token"]
    assert token
    assert primera["captura"]
    assert "apruebes" in primera["resumen"]
    assert "approval_token" in primera["resumen"]

    with pytest.raises(ErrorAnimar):
        ejecutar_etapa(
            "limpieza",
            fotogramas=[{"fotograma": 0, "puntos": PUNTOS}],
            cliente=puente,
            workspace=tmp_path,
        )
    with pytest.raises(ErrorAnimar):
        ejecutar("trazo.linea", {"puntos": PUNTOS, "capa": "Limpieza"}, cliente=puente, workspace=tmp_path)
    ejecutar("captura.lienzo", {"tamano_maximo": 128}, cliente=puente, workspace=tmp_path)
    assert "trazo.linea" not in _metodos(puente)

    with pytest.raises(ErrorAnimar):
        animar_avanzar(cliente=puente, workspace=tmp_path)
    with pytest.raises(ErrorAnimar):
        animar_avanzar(approval_token="", cliente=puente, workspace=tmp_path)
    with pytest.raises(ErrorAnimar):
        animar_avanzar(approval_token="token-invalido", cliente=puente, workspace=tmp_path)
    assert animar_estado()["approval_token"] == token
    assert animar_estado()["estado"] == "esperando_aprobacion"

    segunda = animar_avanzar(
        approval_token=token,
        fotogramas=[{"fotograma": 0, "puntos": PUNTOS}],
        cliente=puente,
        workspace=tmp_path,
        momento=datetime(2026, 12, 17, 19, 10, 0),
    )
    assert segunda["estado"] == "esperando_aprobacion"
    assert segunda["etapa_completada"] == "limpieza"
    assert segunda["etapa_siguiente"] is None
    assert segunda["approval_token"] != token
    assert "trazo.linea" in _metodos(puente)

    with pytest.raises(ErrorAnimar):
        animar_avanzar(approval_token=token, cliente=puente, workspace=tmp_path)
    assert animar_estado()["approval_token"] == segunda["approval_token"]

    cierre = animar_avanzar(approval_token=segunda["approval_token"], cliente=puente, workspace=tmp_path)
    assert cierre["estado"] == "completada"
    assert cierre["cerrada"] is True
    assert animar_estado()["estado"] == "completada"
    assert animar_estado()["approval_token"] is None
    with pytest.raises(ErrorAnimar):
        animar_avanzar(approval_token=segunda["approval_token"], cliente=puente, workspace=tmp_path)


def test_cancelar_invalida_el_token(tmp_path):
    puente = Puente(_documento(tmp_path))
    abierta = animar_iniciar(
        etapas=["timing"],
        fps=8,
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    token = abierta["approval_token"]
    assert animar_cancelar()["estado"] == "cancelada"
    with pytest.raises(ErrorAnimar):
        animar_avanzar(approval_token=token, cliente=puente, workspace=tmp_path)
    assert animar_estado()["estado"] == "cancelada"
