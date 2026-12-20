"""Esquemas GPT/Codex, skills de los 15 comandos y rutas de exportación."""

import asyncio
import json
from pathlib import Path

from krita_assistant_mcp.esquemas import (
    LIMITE_CODEX,
    LIMITE_HOLGURA,
    bytes_esquema,
    esquema_gpt,
    problemas_gpt,
)
from krita_assistant_mcp.etapas import COMANDOS
from krita_assistant_mcp.exportar import exportar_documento
from krita_assistant_mcp.flujo import ejecutar
from krita_assistant_mcp.instalar_codex import instalar_skills, origen_skills
from krita_assistant_mcp.servidor import mcp
from krita_assistant_plugin.rutas_export import carpeta_exportacion
from krita_assistant_plugin.svg_lienzo import ajustar_svg_a_lienzo, factor_ppp

RAIZ = Path(__file__).resolve().parents[1]


def test_cada_input_schema_cabe_en_codex_y_es_estricto_para_gpt():
    async def leer():
        return await mcp.list_tools()

    herramientas = asyncio.run(leer())
    assert herramientas
    maximo = 0
    peor = None
    for herramienta in herramientas:
        esquema = herramienta.input_schema
        tamano = bytes_esquema(esquema)
        if tamano > maximo:
            maximo = tamano
            peor = herramienta.name
        assert tamano <= LIMITE_CODEX, "%s mide %d bytes" % (herramienta.name, tamano)
        assert tamano <= LIMITE_HOLGURA, "%s mide %d bytes, sin holgura" % (herramienta.name, tamano)
        fallos = problemas_gpt(esquema)
        assert fallos == [], "%s: %s" % (herramienta.name, fallos)
        crudo = json.dumps(esquema, ensure_ascii=False)
        assert "anyOf" not in crudo
        assert '"items": {}' not in crudo
    assert peor is not None
    assert maximo <= LIMITE_HOLGURA


def test_el_sanitizador_aplana_anyof_y_completa_items():
    crudo = {
        "title": "Demo",
        "type": "object",
        "properties": {
            "ruta": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None, "title": "Ruta"},
            "puntos": {"anyOf": [{"type": "array", "items": {}}, {"type": "null"}], "title": "Puntos"},
        },
        "required": ["puntos"],
    }
    limpio = esquema_gpt(crudo)
    assert problemas_gpt(limpio) == []
    assert limpio["properties"]["ruta"]["type"] == "string"
    assert limpio["properties"]["puntos"]["items"]["type"] == "array"
    assert "anyOf" not in json.dumps(limpio)


def test_las_skills_de_codex_cubren_los_15_comandos(tmp_path):
    origen = origen_skills()
    for comando in COMANDOS:
        texto = (origen / comando / "SKILL.md").read_text(encoding="utf-8")
        assert texto.startswith("---\n")
        assert "name: %s" % comando in texto
        assert "description:" in texto
        assert "etapa_ejecutar" in texto or comando in {"exportar", "animar"}
    escritos = instalar_skills(origen=origen, home=tmp_path)
    assert len(escritos) == 30
    assert (tmp_path / ".agents" / "skills" / "idea" / "SKILL.md").is_file()
    assert (tmp_path / ".codex" / "skills" / "animar" / "SKILL.md").is_file()
    cuerpo = (RAIZ / ".agents" / "skills" / "huesos" / "SKILL.md").read_text(encoding="utf-8")
    assert "$huesos" in cuerpo
    assert "píxeles" in cuerpo


def test_svg_300_ppp_escala_al_pixel_del_lienzo():
    assert abs(factor_ppp(300) - (300 / 72)) < 1e-9
    svg = ajustar_svg_a_lienzo(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1920 1080"><line x1="0" y1="0" x2="1920" y2="1080"/></svg>',
        1920,
        1080,
        300,
    )
    assert 'width="1920"' in svg
    assert 'height="1080"' in svg
    assert "scale(4.1666666667)" in svg
    assert 'data-krita-ppp="300"' in svg
    otra = ajustar_svg_a_lienzo(svg, 1920, 1080, 300)
    assert otra == svg
    plano = ajustar_svg_a_lienzo('<line x1="0" y1="0" x2="10" y2="10"/>', 640, 360, 72)
    assert "scale(" not in plano
    assert 'width="640"' in plano


def test_exportar_relativo_cae_junto_al_kra(tmp_path):
    kra = tmp_path / "obra" / "Zarek.kra"
    kra.parent.mkdir()
    kra.write_bytes(b"kra")
    destino = carpeta_exportacion("capas", str(kra), "capas")
    assert destino == (kra.parent / "capas").resolve()
    suelto = carpeta_exportacion("capas", None, "capas", cwd=tmp_path)
    assert suelto == (tmp_path / "capas").resolve()


class _PuenteExport:
    def __init__(self, info, png):
        self.info = info
        self.png = png
        self.llamadas = []

    def llamar(self, metodo, params):
        self.llamadas.append((metodo, dict(params)))
        if metodo == "documento.propiedades":
            return self.info
        return {"png_base64": self.png}


def test_capas_exportar_manda_carpeta_absoluta(tmp_path):
    archivo = tmp_path / "Zarek.kra"
    archivo.write_bytes(b"kra")
    puente = _PuenteExport(
        {
            "archivo": str(archivo),
            "nombre": "Zarek",
            "ancho": 8,
            "alto": 8,
            "capas": [{"nombre": "Tinta", "visible": True, "locked": False, "hijos": []}],
        },
        "",
    )
    ejecutar("capas.exportar", {"carpeta": "capas"}, cliente=puente, workspace=tmp_path)
    enviado = next(params["carpeta"] for metodo, params in puente.llamadas if metodo == "capas.exportar")
    assert Path(enviado).is_absolute()
    assert Path(enviado) == (tmp_path / "capas").resolve()


def test_exportar_documento_escribe_en_subcarpeta_predecible(tmp_path):
    from io import BytesIO
    import base64
    from PIL import Image

    imagen = Image.new("RGBA", (8, 6), (1, 2, 3, 255))
    buffer = BytesIO()
    imagen.save(buffer, "PNG")
    png = base64.b64encode(buffer.getvalue()).decode("ascii")
    archivo = tmp_path / "Zarek.kra"
    archivo.write_bytes(b"kra")
    puente = _PuenteExport(
        {
            "archivo": str(archivo),
            "nombre": "Zarek",
            "ancho": 8,
            "alto": 6,
            "capas": [{"nombre": "Tinta", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []}],
        },
        png,
    )
    resultado = exportar_documento(tipo="dibujo", cliente=puente, workspace=tmp_path)
    destino = Path(resultado["archivos"]["png"])
    assert destino == (tmp_path / "exportaciones" / "Zarek" / "lienzo.png").resolve()
    assert destino.is_file()
