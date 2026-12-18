"""Herramientas y prompt boceto registrados en el servidor MCP."""

import ast
import asyncio
import py_compile
from pathlib import Path

from krita_assistant_mcp.etapas import COMANDOS
from krita_assistant_mcp.servidor import mcp

RAIZ = Path(__file__).resolve().parents[1]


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


def test_registra_el_corte_de_la_etapa_1_y_las_herramientas_nuevas():
    async def leer():
        herramientas = await mcp.list_tools()
        prompts = await mcp.list_prompts()
        boceto = await mcp.get_prompt("boceto", {"indicacion": "un gato sentado"})
        return herramientas, prompts, boceto

    herramientas, prompts, boceto = asyncio.run(leer())
    nombres = {herramienta.name for herramienta in herramientas}
    assert {
        "krita_capturar_lienzo",
        "krita_deshacer",
        "krita_ping",
        "krita_pintar_trazo",
        "design_leer",
        "design_crear_o_actualizar",
        "design_registrar_accion",
        "krita_respaldar",
        "krita_capa_referencia",
        "krita_trazo_linea",
        "krita_documento_crear",
        "etapa_resolver",
        "etapa_ejecutar",
        "animar_iniciar",
        "animar_avanzar",
        "animar_estado",
        "animar_cancelar",
        "exportar_ejecutar",
    } <= nombres
    assert len(nombres) == 75
    assert [prompt.name for prompt in prompts] == list(COMANDOS)
    texto = _texto_prompt(boceto)
    assert "krita_capturar_lienzo" in texto
    assert texto.count("krita_capturar_lienzo") >= 2
    assert "krita_pintar_trazo" in texto
    assert "krita_deshacer" in texto
    assert "un gato sentado" in texto
    esquema = next(h for h in herramientas if h.name == "krita_pintar_trazo").input_schema
    assert "puntos" in esquema["properties"]
    assert "nombre_capa" in esquema["properties"]


def test_el_codigo_no_evalua_ni_genera_imagenes():
    fuentes = []
    for carpeta in ("server", "plugin"):
        for path in (RAIZ / carpeta).rglob("*.py"):
            fuentes.append(path.read_text(encoding="utf-8"))
    junto = "\n".join(fuentes)
    assert "eval(" not in junto
    assert "exec(" not in junto
    assert "genai" not in junto.lower()
    ops = RAIZ / "plugin" / "pykrita" / "krita_assistant_plugin" / "ops.py"
    comandos = RAIZ / "plugin" / "pykrita" / "krita_assistant_plugin" / "comandos.py"
    texto = ops.read_text(encoding="utf-8")
    trazo = comandos.read_text(encoding="utf-8")
    assert "paintPath" in texto
    assert "level_of_detail_mode" in texto
    assert "paintLine" in trazo
    assert "_apagar_vista_instantanea" in trazo
    ast.parse(texto)
    ast.parse(trazo)
    py_compile.compile(str(ops), doraise=True)
    py_compile.compile(str(comandos), doraise=True)
