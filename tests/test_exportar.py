"""Exportación: referencias, spritesheet real y ffmpeg sin ejecutarlo de verdad."""

import base64
import json
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from krita_assistant_mcp.exportar import (
    ErrorExportar,
    comando_video,
    descubrir_ffmpeg,
    ensamblar_spritesheet,
    exportar_documento,
)
from krita_assistant_plugin.referencias import ErrorReferencia, clasificar_para_render


def _png(ancho, alto, color):
    imagen = Image.new("RGBA", (ancho, alto), color)
    buffer = BytesIO()
    imagen.save(buffer, "PNG")
    return buffer.getvalue()


def _b64(ancho, alto, color):
    return base64.b64encode(_png(ancho, alto, color)).decode("ascii")


class Puente:
    def __init__(self, info, png):
        self.info = info
        self.png = png
        self.llamadas = []

    def llamar(self, metodo, params):
        self.llamadas.append((metodo, dict(params)))
        if metodo == "documento.propiedades":
            return self.info
        return {"png_base64": self.png, "fotograma": params.get("fotograma")}


def _documento(tmp_path, capas):
    archivo = tmp_path / "Zarek-saltar.kra"
    archivo.write_bytes(b"kra-original")
    return {
        "archivo": str(archivo),
        "nombre": "Zarek-saltar",
        "ancho": 10,
        "alto": 8,
        "capas": capas,
    }


def _capas(referencia_visible=False, referencia_locked=True, guia_visible=False, guia_locked=True):
    return [
        {"nombre": "Lineart", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []},
        {"nombre": "Boceto", "tipo": "paintlayer", "visible": False, "locked": False, "hijos": []},
        {
            "nombre": "referencia: pose",
            "tipo": "paintlayer",
            "visible": referencia_visible,
            "locked": referencia_locked,
            "hijos": [],
        },
        {
            "nombre": "guia: huesos",
            "tipo": "paintlayer",
            "visible": guia_visible,
            "locked": guia_locked,
            "hijos": [],
        },
        {"nombre": "Guías", "tipo": "grouplayer", "visible": True, "locked": False, "hijos": []},
    ]


def test_el_spritesheet_real_guarda_png_y_metadata(tmp_path):
    rutas = []
    colores = [(255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255), (255, 255, 0, 255)]
    for indice, color in enumerate(colores):
        ruta = tmp_path / ("cuadro_%04d.png" % indice)
        ruta.write_bytes(_png(8, 6, color))
        rutas.append(ruta)
    meta = ensamblar_spritesheet(
        rutas,
        tmp_path / "spritesheet.png",
        tmp_path / "spritesheet.json",
        columnas=2,
        fps=12,
    )
    assert meta == {"ancho": 8, "alto": 6, "columnas": 2, "filas": 2, "fps": 12, "fotogramas": 4}
    escrito = json.loads((tmp_path / "spritesheet.json").read_text(encoding="utf-8"))
    assert escrito == meta
    hoja = Image.open(tmp_path / "spritesheet.png")
    assert hoja.size == (16, 12)
    assert hoja.getpixel((0, 0)) == (255, 0, 0, 255)
    assert hoja.getpixel((8, 0)) == (0, 255, 0, 255)
    assert hoja.getpixel((0, 6)) == (0, 0, 255, 255)
    assert hoja.getpixel((8, 6)) == (255, 255, 0, 255)
    hoja.close()


def test_rechaza_referencia_o_guia_visible_o_desbloqueada(tmp_path):
    png = _b64(10, 8, (1, 2, 3, 255))
    for capas in (
        _capas(referencia_visible=True),
        _capas(referencia_locked=False),
        _capas(guia_visible=True),
        _capas(guia_locked=False),
    ):
        puente = Puente(_documento(tmp_path, capas), png)
        with pytest.raises(ErrorReferencia):
            exportar_documento(tipo="animación", fps=12, fin=1, cliente=puente, workspace=tmp_path)
        assert "captura.fotograma" not in [nombre for nombre, _params in puente.llamadas]
        assert "capa.visibilidad" not in [nombre for nombre, _params in puente.llamadas]
    assert (tmp_path / "Zarek-saltar.kra").read_bytes() == b"kra-original"
    assert not (tmp_path / "exportaciones").exists()


def test_exportar_animacion_arma_secuencia_spritesheet_y_el_comando_de_video(tmp_path):
    png = _b64(10, 8, (9, 8, 7, 255))
    info = _documento(tmp_path, _capas())
    incluidas, excluidas = clasificar_para_render(info["capas"])
    assert incluidas == ["Lineart"]
    assert "referencia: pose" in excluidas
    assert "guia: huesos" in excluidas
    assert "Boceto" in excluidas
    puente = Puente(info, png)
    vistos = []

    def correr(comando):
        vistos.append(list(comando))
        return {"codigo": 0}

    resultado = exportar_documento(
        tipo="animación",
        fps=12,
        inicio=0,
        fin=1,
        columnas=2,
        cliente=puente,
        workspace=tmp_path,
        correr_ffmpeg=correr,
        descubrir=lambda: {"ejecutable": r"C:\Program Files\Krita (x64)\bin\ffmpeg.exe", "origen": "krita"},
        listar_encoders_fn=lambda _exe: " V....D libx264             libx264 H.264",
    )
    assert resultado["formatos"] == ["secuencia", "spritesheet", "mp4"]
    assert resultado["modifico_documento"] is False
    assert resultado["respaldo"] is None
    assert "referencia: pose" in resultado["excluidas"]
    assert "guia: huesos" in resultado["excluidas"]
    assert "Boceto" in resultado["excluidas"]
    assert resultado["incluidas"] == ["Lineart"]
    assert [nombre for nombre, _params in puente.llamadas] == [
        "documento.propiedades",
        "captura.fotograma",
        "captura.fotograma",
    ]
    assert "capa.visibilidad" not in [nombre for nombre, _params in puente.llamadas]
    meta = json.loads(Path(resultado["archivos"]["metadata"]).read_text(encoding="utf-8"))
    assert meta["ancho"] == 10
    assert meta["alto"] == 8
    assert meta["columnas"] == 2
    assert meta["filas"] == 1
    assert meta["fps"] == 12
    assert meta["fotogramas"] == 2
    hoja = Image.open(resultado["archivos"]["spritesheet"])
    assert hoja.size == (20, 8)
    hoja.close()
    assert len(vistos) == 1
    comando = vistos[0]
    assert comando[0].endswith("ffmpeg.exe")
    assert "libx264" in comando
    assert "yuv420p" in comando
    assert "12" in comando
    assert comando[-1].endswith("video.mp4")
    assert (tmp_path / "Zarek-saltar.kra").read_bytes() == b"kra-original"

    webm = comando_video(comando[0], "cuadros/cuadro_%04d.png", "salida.webm", "webm", 12)
    assert "libvpx-vp9" in webm
    assert webm[-1] == "salida.webm"
    gif = comando_video(comando[0], "cuadros/cuadro_%04d.png", "salida.gif", "gif", 12)
    assert gif[-1] == "salida.gif"
    assert "libx264" not in gif


def test_el_dibujo_estatico_sale_en_png_y_no_pisa_el_kra(tmp_path):
    png = _b64(10, 8, (4, 5, 6, 255))
    puente = Puente(_documento(tmp_path, _capas()), png)
    resultado = exportar_documento(tipo="dibujo", cliente=puente, workspace=tmp_path)
    assert resultado["formatos"] == ["png"]
    assert resultado["videos"] == []
    destino = Path(resultado["archivos"]["png"])
    assert destino.name == "lienzo.png"
    assert destino.read_bytes() == _png(10, 8, (4, 5, 6, 255))
    assert [nombre for nombre, _params in puente.llamadas] == ["documento.propiedades", "captura.lienzo"]
    assert (tmp_path / "Zarek-saltar.kra").read_bytes() == b"kra-original"
    with pytest.raises(ErrorExportar):
        exportar_documento(
            tipo="dibujo",
            nombre="Zarek-saltar.kra",
            cliente=puente,
            workspace=tmp_path,
        )


def test_descubre_ffmpeg_en_la_variable_en_krita_o_en_el_path(tmp_path):
    exe = tmp_path / "ffmpeg.exe"
    exe.write_bytes(b"MZ")
    hallado = descubrir_ffmpeg(entorno={"KRITA_FFMPEG_PATH": str(exe)}, rutas=[])
    assert hallado["origen"] == "KRITA_FFMPEG_PATH"
    assert hallado["ejecutable"] == str(exe)

    instalado = tmp_path / "Krita (x64)" / "bin" / "ffmpeg.exe"
    instalado.parent.mkdir(parents=True)
    instalado.write_bytes(b"MZ")
    de_krita = descubrir_ffmpeg(entorno={}, rutas=[instalado])
    assert de_krita["origen"] == "krita"
    assert de_krita["ejecutable"] == str(instalado)

    del_path = descubrir_ffmpeg(entorno={}, rutas=[], cuales=lambda _nombre: r"C:\tools\ffmpeg.exe")
    assert del_path["origen"] == "path"

    with pytest.raises(ErrorExportar) as falta:
        descubrir_ffmpeg(entorno={}, rutas=[], cuales=lambda _nombre: None)
    assert "ffmpeg" in str(falta.value).lower()
    assert "KRITA_FFMPEG_PATH" in str(falta.value)

    with pytest.raises(ErrorExportar):
        descubrir_ffmpeg(entorno={"KRITA_FFMPEG_PATH": str(tmp_path / "no-esta.exe")}, rutas=[])
