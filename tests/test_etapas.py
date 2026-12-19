"""Prompts, defaults y ciclo de los nueve comandos de dibujo y revisión."""

import asyncio
from datetime import datetime

import pytest

from krita_assistant_mcp.ciclo import ejecutar_etapa
from krita_assistant_mcp.diseno import crear_o_actualizar
from krita_assistant_mcp.etapas import (
    COMANDOS,
    ETAPAS,
    PROHIBIDOS,
    ErrorEtapa,
    especificacion,
    permitido,
    resolver,
)
from krita_assistant_mcp.servidor import mcp

MOMENTO = datetime(2026, 12, 17, 18, 5, 0)
SVG = '<line x1="0" y1="0" x2="80" y2="120" stroke="#222" stroke-width="2"/>'
PUNTOS = [[10, 10, 0.2], [40, 80, 0.9], [70, 20, 0.4]]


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
                    "b)_Basic-1",
                    "a)_Eraser_Circle",
                ]
            }
        return {"ok": True, "metodo": metodo}


def _documento(tmp_path, capas=None):
    archivo = tmp_path / "Zarek-saltar.kra"
    archivo.write_bytes(b"kra-original")
    return {
        "archivo": str(archivo),
        "nombre": "Zarek-saltar",
        "ancho": 1920,
        "alto": 1080,
        "capas": capas
        if capas is not None
        else [
            {"nombre": "Fondo", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []},
        ],
    }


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


def _fila(tmp_path, comando, capa="", trazo="", rol="", presion=""):
    trabajo = tmp_path / "Zarek-saltar.design.md"
    if not trabajo.is_file():
        crear_o_actualizar(trabajo, workspace=tmp_path)
    texto = trabajo.read_text(encoding="utf-8")
    bloque = (
        "\n## Etapas\n"
        "| etapa | capa | trazo | rol | presión |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
        "| %s | %s | %s | %s | %s |\n" % (comando, capa, trazo, rol, presion)
    )
    if "## Etapas" in texto:
        texto = texto.split("## Etapas", 1)[0].rstrip() + bloque
    else:
        texto = texto.rstrip() + bloque
    trabajo.write_text(texto + "\n", encoding="utf-8")
    return trabajo


def test_los_nueve_prompts_se_registran_y_se_renderizan():
    async def leer():
        prompts = await mcp.list_prompts()
        textos = {}
        for prompt in prompts:
            render = await mcp.get_prompt(prompt.name, {"indicacion": "un gato sentado"})
            textos[prompt.name] = _texto_prompt(render)
        return [prompt.name for prompt in prompts], textos

    nombres, textos = asyncio.run(leer())
    assert nombres == [etapa.nombre for etapa in ETAPAS]
    assert len(COMANDOS) == 15
    assert list(COMANDOS) == [etapa.nombre for etapa in ETAPAS]
    assert set(textos) == set(COMANDOS)
    for nombre, texto in textos.items():
        assert "un gato sentado" in texto
        assert "referencia:" in texto
        assert "generar imágenes" in texto.lower() or "Generar imágenes" in texto
        ficha = next(etapa for etapa in ETAPAS if etapa.nombre == nombre)
        for frase in ficha.nunca:
            assert frase in texto
    boceto = textos["boceto"]
    assert boceto.count("krita_capturar_lienzo") >= 2
    assert "paintPath" in boceto
    assert "krita_pintar_trazo" in boceto
    assert ".krita-backups/" in boceto
    assert "## Registro" in boceto
    assert "rol de pincel: boceto" in boceto.lower()
    assert "paintlayer" in boceto
    huesos = textos["huesos"]
    assert "vector SVG" in huesos
    assert "raster (paintlayer)" in huesos
    assert "solo lectura" in textos["revisar"].lower()
    assert "krita_pintar_trazo" in textos["revisar"]
    assert "respaldo" in textos["revisar"].lower()
    ficha = especificacion()
    assert [item["nombre"] for item in ficha] == nombres
    huesos_ficha = especificacion("huesos")
    assert huesos_ficha["capa"] == {"dibujo": "vector", "animacion": "paintlayer"}
    assert huesos_ficha["trazo"] == {"dibujo": "svg", "animacion": "paintPath"}
    assert especificacion("volumenes")["capa"]["dibujo"] == "vector"
    assert especificacion("volumenes")["capa"]["animacion"] == "paintlayer"
    assert especificacion("revisar")["solo_lectura"] is True
    for etapa in ETAPAS:
        assert PROHIBIDOS.isdisjoint(etapa.metodos)


def test_huesos_y_volumenes_cambian_con_el_modo_el_prompt_y_el_diseno(tmp_path):
    assert resolver("huesos")["capa"] == "vector"
    assert resolver("huesos")["trazo"] == "svg"
    assert resolver("volumenes", tipo="animación")["capa"] == "paintlayer"
    assert resolver("volumenes", tipo="animación")["trazo"] == "paintPath"
    assert resolver("huesos", tipo="dibujo")["presion"] is False

    trabajo = tmp_path / "Zarek-saltar.design.md"
    crear_o_actualizar(trabajo, {"tipo": "dibujo"}, workspace=tmp_path)
    _fila(tmp_path, "huesos", capa="paintlayer")
    desde_diseno = resolver("huesos", ruta=trabajo, workspace=tmp_path)
    assert desde_diseno["capa"] == "paintlayer"
    assert desde_diseno["trazo"] == "paintPath"
    assert desde_diseno["origen_capa"] == "trabajo"

    con_prompt = resolver("huesos", ruta=trabajo, capa="vector", trazo="svg", workspace=tmp_path)
    assert con_prompt["capa"] == "vector"
    assert con_prompt["trazo"] == "svg"
    assert con_prompt["origen_capa"] == "prompt"
    assert con_prompt["origen_trazo"] == "prompt"

    master = tmp_path / "master-zarek.design.md"
    master.write_text(
        "# Zarek\n\n## Etapas\n"
        "| etapa | capa | trazo | rol | presión |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
        "| volumenes | paintlayer | paintPath |  |  |\n",
        encoding="utf-8",
    )
    crear_o_actualizar(
        trabajo,
        {"master": "master-zarek.design.md", "tipo": "dibujo"},
        workspace=tmp_path,
    )
    # La fila de huesos sigue en el trabajo; volumenes solo está en el master.
    heredado = resolver("volumenes", ruta=trabajo, workspace=tmp_path)
    assert heredado["capa"] == "paintlayer"
    assert heredado["trazo"] == "paintPath"
    assert heredado["origen_capa"] == "master"
    propio = resolver("volumenes", ruta=trabajo, capa="vector", workspace=tmp_path)
    assert propio["capa"] == "vector"
    assert propio["trazo"] == "svg"
    assert propio["origen_capa"] == "prompt"

    with pytest.raises(ErrorEtapa):
        resolver("huesos", capa="vector", trazo="paintLine")


def test_lineart_usa_presion_y_el_prompt_puede_pedir_paintpath():
    base = resolver("lineart")
    assert base["capa"] == "paintlayer"
    assert base["trazo"] == "paintLine"
    assert base["presion"] is True
    assert base["rol"] == "tinta"
    uniforme = resolver("lineart", trazo="paintPath")
    assert uniforme["trazo"] == "paintPath"
    assert uniforme["presion"] is False
    assert uniforme["origen_trazo"] == "prompt"
    with pytest.raises(ErrorEtapa):
        resolver("lineart", trazo="paintPath", presion=True)


def test_boceto_sigue_el_ciclo_y_respeta_el_pincel_del_diseno(tmp_path):
    crear_o_actualizar(
        tmp_path / "Zarek-saltar.design.md",
        {"pinceles": {"boceto": {"preset": "c)_Pencil-1_Hard"}}, "decision": "2026-12-17: el boceto se queda suelto."},
        workspace=tmp_path,
    )
    puente = Puente(_documento(tmp_path))
    resultado = ejecutar_etapa(
        "boceto",
        puntos=PUNTOS,
        indicacion="gesto de salto",
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert _metodos(puente) == [
        "documento.propiedades",
        "pincel.listar",
        "captura.lienzo",
        "capa.crear_raster",
        "trazo.pintar",
        "captura.lienzo",
        "documento.guardar",
    ]
    assert puente.llamadas[3][1]["nombre"] == "Boceto"
    assert puente.llamadas[4][1]["preset"] == "c)_Pencil-1_Hard"
    assert puente.llamadas[4][1]["nombre_capa"] == "Boceto"
    assert "rol" not in puente.llamadas[4][1]
    copia = tmp_path / ".krita-backups" / "Zarek-saltar_2026-12-17_18-05-00.kra"
    assert copia.read_bytes() == b"kra-original"
    assert resultado["respaldo"] == str(copia)
    assert _metodos(puente).index("captura.lienzo") < _metodos(puente).index("trazo.pintar")
    registro = (tmp_path / "Zarek-saltar.design.md").read_text(encoding="utf-8")
    assert registro.count("`/boceto`:") == 1
    assert "capas Boceto" in registro
    assert ".krita-backups" in registro
    assert "2026-12-17: el boceto se queda suelto." in registro
    assert resultado["plan"]["trazo"] == "paintPath"
    assert resultado["plan"]["rol"] == "boceto"


def test_el_override_del_prompt_cambia_la_llamada_y_queda_en_el_diseno(tmp_path):
    _fila(tmp_path, "huesos", capa="vector", trazo="svg")
    puente = Puente(_documento(tmp_path))
    ejecutar_etapa(
        "huesos",
        tipo_capa="paintlayer",
        puntos=PUNTOS,
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert "capa.crear_raster" in _metodos(puente)
    assert "trazo.pintar" in _metodos(puente)
    assert "vector.anadir" not in _metodos(puente)
    texto = (tmp_path / "Zarek-saltar.design.md").read_text(encoding="utf-8")
    assert "| huesos | paintlayer |" in texto
    assert "2026-12-17: qué se decidió y por qué." in texto or "YYYY-MM-DD" in texto


def test_huesos_en_animacion_es_raster_y_en_dibujo_es_svg(tmp_path):
    estatico = Puente(_documento(tmp_path))
    ejecutar_etapa("huesos", svg=SVG, cliente=estatico, workspace=tmp_path, momento=MOMENTO)
    assert "capa.crear_vector" in _metodos(estatico)
    assert "vector.anadir" in _metodos(estatico)
    assert "trazo.pintar" not in _metodos(estatico)
    assert next(params["svg"] for metodo, params in estatico.llamadas if metodo == "vector.anadir") == SVG

    crear_o_actualizar(tmp_path / "Zarek-correr.design.md", {"tipo": "animación"}, workspace=tmp_path)
    archivo = tmp_path / "Zarek-correr.kra"
    archivo.write_bytes(b"kra-anim")
    info = _documento(tmp_path)
    info["archivo"] = str(archivo)
    info["nombre"] = "Zarek-correr"
    animado = Puente(info)
    ejecutar_etapa(
        "huesos",
        ruta=tmp_path / "Zarek-correr.design.md",
        puntos=PUNTOS,
        cliente=animado,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert "capa.crear_raster" in _metodos(animado)
    assert "trazo.pintar" in _metodos(animado)
    assert next(params["nombre_capa"] for metodo, params in animado.llamadas if metodo == "trazo.pintar") == "Huesos"


def test_volumenes_no_borra_huesos_y_lineart_no_borra_guias(tmp_path):
    assert not permitido("volumenes", "capa.borrar")
    assert not permitido("lineart", "capa.borrar")
    assert not permitido("boceto", "capas.exportar")
    assert not permitido("revisar", "capa.mover")
    assert permitido("revisar", "captura.lienzo")
    info = _documento(
        tmp_path,
        capas=[
            {"nombre": "Boceto", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []},
            {"nombre": "Huesos", "tipo": "vectorlayer", "visible": True, "locked": False, "hijos": []},
        ],
    )
    puente = Puente(info)
    ejecutar_etapa("volumenes", svg=SVG, cliente=puente, workspace=tmp_path, momento=MOMENTO)
    assert "capa.borrar" not in _metodos(puente)
    assert next(params["capa"] for metodo, params in puente.llamadas if metodo == "vector.anadir") == "Volumenes"
    with pytest.raises(ErrorEtapa):
        ejecutar_etapa("volumenes", svg=SVG, nombre_capa="Huesos", cliente=Puente(info), workspace=tmp_path)

    tinta = Puente(info)
    ejecutar_etapa("lineart", puntos=PUNTOS, cliente=tinta, workspace=tmp_path, momento=datetime(2026, 12, 17, 18, 6, 0))
    assert "trazo.linea" in _metodos(tinta)
    assert "capa.borrar" not in _metodos(tinta)
    tinta_trazo = next(params for metodo, params in tinta.llamadas if metodo == "trazo.linea")
    assert tinta_trazo["capa"] == "Lineart"
    assert tinta_trazo["preset"] == "d)_Ink-3_Gpen"

    uniforme = Puente(info)
    ejecutar_etapa(
        "lineart",
        trazo="paintPath",
        puntos=PUNTOS,
        cliente=uniforme,
        workspace=tmp_path,
        momento=datetime(2026, 12, 17, 18, 7, 0),
    )
    assert "trazo.pintar" in _metodos(uniforme)
    assert "trazo.linea" not in _metodos(uniforme)


def test_color_queda_bajo_el_lineart_y_sombras_no_pintan_el_color(tmp_path):
    info = _documento(
        tmp_path,
        capas=[
            {"nombre": "Color", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []},
            {"nombre": "Lineart", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []},
        ],
    )
    color = Puente(info)
    ejecutar_etapa("color", color="#c4554a", cliente=color, workspace=tmp_path, momento=MOMENTO)
    relleno = next(params for metodo, params in color.llamadas if metodo == "forma.rellenar")
    assert relleno["capa"] == "Color"
    assert relleno["color"] == "#c4554a"
    assert relleno["ancho"] == 1920
    mover = next(params for metodo, params in color.llamadas if metodo == "capa.mover")
    assert mover == {"capa": "Color", "debajo_de": "Lineart"}
    assert "trazo.pintar" not in _metodos(color)
    assert "trazo.linea" not in _metodos(color)

    sombras = Puente(info)
    ejecutar_etapa("sombras", puntos=PUNTOS, cliente=sombras, workspace=tmp_path, momento=MOMENTO)
    assert next(params for metodo, params in sombras.llamadas if metodo == "trazo.linea")["capa"] == "Sombras"
    fusion = next(params for metodo, params in sombras.llamadas if metodo == "capa.modo_fusion")
    assert fusion["capa"] == "Sombras"
    assert fusion["modo"] == "multiply"
    assert fusion["heredar_alfa"] is True
    assert next(params for metodo, params in sombras.llamadas if metodo == "capa.mover")["debajo_de"] == "Lineart"
    pintadas = [params.get("capa") or params.get("nombre_capa") for metodo, params in sombras.llamadas if metodo.startswith("trazo.")]
    assert pintadas == ["Sombras"]

    cel = Puente(info)
    ejecutar_etapa("sombras", puntos=PUNTOS, estilo="sombra cel", cliente=cel, workspace=tmp_path, momento=MOMENTO)
    assert "trazo.pintar" in _metodos(cel)
    assert next(params for metodo, params in cel.llamadas if metodo == "capa.modo_fusion")["modo"] == "normal"


def test_detalles_pinta_con_presion_en_su_capa(tmp_path):
    puente = Puente(_documento(tmp_path))
    ejecutar_etapa("detalles", puntos=PUNTOS, cliente=puente, workspace=tmp_path, momento=MOMENTO)
    assert "capa.mover" not in _metodos(puente)
    assert "capa.transformar" not in _metodos(puente)
    trazo = next(params for metodo, params in puente.llamadas if metodo == "trazo.linea")
    assert trazo["capa"] == "Detalles"
    assert trazo["preset"] == "b)_Basic-5_Size_Opacity"
    assert trazo["puntos"][1][2] == 0.9


def test_revisar_es_solo_lectura(tmp_path):
    trabajo = tmp_path / "Zarek-saltar.design.md"
    crear_o_actualizar(
        trabajo,
        {"sujeto": "Salta con la capa al viento.", "decision": "2026-12-17: no se redibuja el salto."},
        workspace=tmp_path,
    )
    antes = trabajo.read_text(encoding="utf-8")
    info = _documento(tmp_path)
    with pytest.raises(ErrorEtapa):
        ejecutar_etapa("revisar", puntos=PUNTOS, cliente=Puente(info), workspace=tmp_path)
    assert trabajo.read_text(encoding="utf-8") == antes
    assert list((tmp_path / ".krita-backups").glob("*.kra")) == []

    puente = Puente(info)
    resultado = ejecutar_etapa(
        "revisar",
        indicacion="la silueta del salto",
        capas_captura=["Lineart"],
        cliente=puente,
        workspace=tmp_path,
    )
    assert set(_metodos(puente)) <= {"documento.propiedades", "captura.lienzo", "captura.capa", "capa.listar"}
    assert _metodos(puente).count("captura.lienzo") == 1
    assert puente.llamadas[2] == ("captura.capa", {"capa": "Lineart", "tamano_maximo": 1280})
    assert resultado["solo_lectura"] is True
    assert resultado["modifico_documento"] is False
    assert resultado["respaldo"] is None
    assert resultado["diseno"]["sujeto"] == "Salta con la capa al viento."
    assert "no se redibuja el salto" in resultado["diseno"]["decisiones"][0] or any(
        "no se redibuja el salto" in item for item in resultado["diseno"]["decisiones"]
    )
    assert trabajo.read_text(encoding="utf-8") == antes
    assert list((tmp_path / ".krita-backups").glob("*.kra")) == []
    with pytest.raises(ErrorEtapa):
        resolver("revisar", trazo="paintLine")


def test_idea_no_pinta_ni_pisa_decisiones_y_prepara_grupos_solo_si_se_pide(tmp_path):
    trabajo = tmp_path / "Zarek-saltar.design.md"
    crear_o_actualizar(trabajo, {"decision": "2026-12-17: la capa roja no cambia."}, workspace=tmp_path)
    antes = trabajo.read_text(encoding="utf-8")
    with pytest.raises(ErrorEtapa):
        ejecutar_etapa("idea", ruta=trabajo, puntos=PUNTOS, cliente=Puente(_documento(tmp_path)), workspace=tmp_path)
    assert trabajo.read_text(encoding="utf-8") == antes

    puente = Puente(_documento(tmp_path))
    ejecutar_etapa(
        "idea",
        ruta=trabajo,
        sujeto="Zarek salta el muro.",
        decision="2026-12-17: el fondo queda en silencio.",
        master="zarek",
        indicacion="ficha del salto",
        cliente=puente,
        workspace=tmp_path,
        momento=MOMENTO,
    )
    assert puente.llamadas == []
    assert list((tmp_path / ".krita-backups").glob("*.kra")) == []
    texto = trabajo.read_text(encoding="utf-8")
    assert "Zarek salta el muro." in texto
    assert "2026-12-17: la capa roja no cambia." in texto
    assert "2026-12-17: el fondo queda en silencio." in texto
    assert "- master: master-zarek.design.md" in texto
    assert "`/idea`:" in texto
    assert "sin respaldo" in texto
    master = (tmp_path / "master-zarek.design.md").read_text(encoding="utf-8")
    assert "Zarek-saltar.design.md" not in master

    con_lienzo = Puente(_documento(tmp_path))
    ejecutar_etapa(
        "idea",
        ruta=trabajo,
        preparar_lienzo=True,
        grupos=["Guías"],
        cliente=con_lienzo,
        workspace=tmp_path,
        momento=datetime(2026, 12, 17, 18, 8, 0),
    )
    assert _metodos(con_lienzo) == [
        "documento.propiedades",
        "captura.lienzo",
        "capa.crear_grupo",
        "captura.lienzo",
        "documento.guardar",
    ]
    assert con_lienzo.llamadas[2][1] == {"nombre": "Guías"}
    assert "trazo.pintar" not in _metodos(con_lienzo)
    assert "vector.anadir" not in _metodos(con_lienzo)
    assert (tmp_path / ".krita-backups" / "Zarek-saltar_2026-12-17_18-08-00.kra").is_file()
    assert "2026-12-17: la capa roja no cambia." in trabajo.read_text(encoding="utf-8")


def test_no_pinta_referencias_ni_acepta_imagenes_en_el_svg(tmp_path):
    info = _documento(tmp_path)
    with pytest.raises(ErrorEtapa):
        ejecutar_etapa(
            "boceto",
            puntos=PUNTOS,
            nombre_capa="referencia: pose",
            cliente=Puente(info),
            workspace=tmp_path,
        )
    assert list((tmp_path / ".krita-backups").glob("*.kra")) == []

    bloqueada = _documento(
        tmp_path,
        capas=[{"nombre": "Boceto", "tipo": "paintlayer", "visible": True, "locked": True, "hijos": []}],
    )
    puente = Puente(bloqueada)
    with pytest.raises(ErrorEtapa):
        ejecutar_etapa("boceto", puntos=PUNTOS, cliente=puente, workspace=tmp_path)
    assert _metodos(puente) == ["documento.propiedades"]
    assert list((tmp_path / ".krita-backups").glob("*.kra")) == []

    with pytest.raises(ErrorEtapa):
        ejecutar_etapa(
            "huesos",
            svg='<image href="data:image/png;base64,aaaa"/>',
            cliente=Puente(info),
            workspace=tmp_path,
        )
    assert list((tmp_path / ".krita-backups").glob("*.kra")) == []
