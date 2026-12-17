"""Serialización PNG de la captura, sin Krita."""

import base64
import io

import pytest
from PIL import Image

from krita_assistant_mcp.captura import serializar_captura
from krita_assistant_mcp.servidor import respuesta_captura, respuesta_trazo


def _png(ancho=4, alto=3):
    buffer = io.BytesIO()
    Image.new("RGB", (ancho, alto), (12, 34, 56)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_reduce_un_png_grande():
    info = serializar_captura(_png(3000, 1200), origen="documento", ancho_lienzo=3000, alto_lienzo=1200)
    assert max(info["ancho"], info["alto"]) <= 2048
    assert info["lienzo"] == {"ancho": 3000, "alto": 1200}
    assert base64.b64decode(info["png_base64"]).startswith(b"\x89PNG\r\n\x1a\n")


def test_serializa_png_y_rechaza_basura():
    info = serializar_captura(_png(), origen="documento", ancho_lienzo=100, alto_lienzo=80)
    png = base64.b64decode(info["png_base64"])
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert info["ancho"] == 4
    assert info["alto"] == 3
    assert info["mime"] == "image/png"
    assert info["lienzo"] == {"ancho": 100, "alto": 80}
    with pytest.raises(ValueError):
        serializar_captura(b"esto no es un png", origen="documento", ancho_lienzo=1, alto_lienzo=1)


def test_respuesta_de_captura_lleva_texto_e_imagen():
    png = _png()
    resultado = respuesta_captura(
        {
            "png_base64": base64.b64encode(png).decode("ascii"),
            "origen": "capa",
            "ancho": 4,
            "alto": 3,
            "lienzo": {"ancho": 20, "alto": 10},
            "capa": "Boceto",
        }
    )
    tipos = [bloque.type for bloque in resultado.content]
    assert tipos == ["text", "image"]
    assert "Boceto" in resultado.content[0].text
    assert resultado.content[1].mime_type == "image/png"


def test_respuesta_de_trazo_incluye_la_captura_opcional():
    bruto = {
        "capa": "Boceto",
        "capa_creada": True,
        "pasos_nativos": 2,
        "preset": "c)_Pencil-2",
        "oculta": False,
        "aviso_captura": None,
        "captura": {
            "png_base64": base64.b64encode(_png()).decode("ascii"),
            "origen": "documento",
            "lienzo": {"ancho": 64, "alto": 64},
        },
    }
    resultado = respuesta_trazo(bruto)
    assert any(bloque.type == "image" for bloque in resultado.content)
    texto = resultado.content[0].text
    assert "Boceto" in texto
    assert "paintPath" in texto
    assert "krita_deshacer" in texto
