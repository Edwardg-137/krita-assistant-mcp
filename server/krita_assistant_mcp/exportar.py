"""Exportación compuesta: validación, spritesheet con Pillow y video con ffmpeg.

No modifica el .kra, no enciende capas ocultas y no mete en el render las capas
`referencia:` ni las guías marcadas.
"""

import base64
import json
import math
import os
import re
import shutil
import subprocess
from io import BytesIO
from pathlib import Path

from krita_assistant_mcp.diseno import registrar_accion
from krita_assistant_mcp.etapas import modo_de
from krita_assistant_mcp.rutas import resolver_carpeta_salida
from krita_assistant_plugin.referencias import ErrorReferencia, clasificar_para_render, validar_exportacion

try:
    from PIL import Image
except ImportError:  # pragma: no cover - pillow es dependencia del proyecto
    Image = None


class ErrorExportar(ValueError):
    """No se puede exportar."""


_VIDEO = {"mp4", "webm", "gif"}
_ENCODERS_MP4 = ("libx264", "libopenh264", "mpeg4")


def ensamblar_spritesheet(rutas, destino_png, destino_json, *, columnas=None, filas=None, fps=None):
    """Arma la grilla real y el JSON de metadata a partir de PNG ya escritos."""
    if Image is None:
        raise ErrorExportar("Falta Pillow para armar el spritesheet.")
    imagenes = []
    for ruta in rutas:
        with Image.open(ruta) as abierta:
            imagenes.append(abierta.convert("RGBA"))
    if not imagenes:
        raise ErrorExportar("No hay fotogramas para el spritesheet.")
    ancho, alto = imagenes[0].size
    for imagen in imagenes:
        if imagen.size != (ancho, alto):
            raise ErrorExportar("Los fotogramas del spritesheet no miden lo mismo.")
    cantidad = len(imagenes)
    columnas, filas = _grilla(cantidad, columnas, filas)
    hoja = Image.new("RGBA", (columnas * ancho, filas * alto), (0, 0, 0, 0))
    for indice, imagen in enumerate(imagenes):
        hoja.paste(imagen, ((indice % columnas) * ancho, (indice // columnas) * alto))
    destino_png = Path(destino_png)
    destino_png.parent.mkdir(parents=True, exist_ok=True)
    hoja.save(destino_png, "PNG")
    for imagen in imagenes:
        imagen.close()
    meta = {
        "ancho": ancho,
        "alto": alto,
        "columnas": columnas,
        "filas": filas,
        "fps": fps,
        "fotogramas": cantidad,
    }
    Path(destino_json).write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def rutas_krita():
    """Rutas habituales del ffmpeg.exe que trae Krita 5.2+ en Windows."""
    bases = []
    for variable in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)", "LOCALAPPDATA"):
        valor = os.environ.get(variable)
        if valor:
            bases.append(Path(valor))
    candidatos = []
    for base in bases:
        candidatos.append(base / "Krita (x64)" / "bin" / "ffmpeg.exe")
        candidatos.append(base / "Krita" / "bin" / "ffmpeg.exe")
    programas86 = os.environ.get("ProgramFiles(x86)")
    if programas86:
        candidatos.append(Path(programas86) / "Steam" / "steamapps" / "common" / "Krita" / "bin" / "ffmpeg.exe")
    # Esta máquina tiene Krita en F:. También vale el ffmpeg que va junto a krita.exe.
    candidatos.append(Path(r"F:\Program Files\Krita (x64)\bin\ffmpeg.exe"))
    candidatos.append(Path(r"F:\Program Files\Krita\bin\ffmpeg.exe"))
    krita = shutil.which("krita")
    if krita:
        candidatos.append(Path(krita).resolve().parent / "ffmpeg.exe")
    return candidatos


def descubrir_ffmpeg(entorno=None, cuales=None, rutas=None):
    """KRITA_FFMPEG_PATH, luego la instalación de Krita, luego el PATH."""
    entorno = os.environ if entorno is None else entorno
    explicito = entorno.get("KRITA_FFMPEG_PATH")
    if explicito:
        path = Path(explicito)
        if path.is_dir():
            path = path / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        if path.is_file():
            return {"ejecutable": str(path), "origen": "KRITA_FFMPEG_PATH"}
        raise ErrorExportar(
            "KRITA_FFMPEG_PATH no apunta a un ffmpeg que exista: %s." % explicito
        )
    candidatos = rutas_krita() if rutas is None else list(rutas)
    for candidato in candidatos:
        if Path(candidato).is_file():
            return {"ejecutable": str(candidato), "origen": "krita"}
    hallado = (cuales or shutil.which)("ffmpeg")
    if hallado:
        return {"ejecutable": hallado, "origen": "path"}
    raise ErrorExportar(
        "No encontré ffmpeg. Busqué KRITA_FFMPEG_PATH, el ffmpeg.exe de Krita "
        "(Program Files, F:\\Program Files\\Krita (x64)\\bin, la carpeta de krita.exe y Steam) y el PATH. "
        "Sin eso no puedo generar el video."
    )


def elegir_encoder(listado, formato="mp4"):
    """Primer encoder usable. Vacío significa que no se pudo preguntar y se deja libx264."""
    if str(formato).lower() != "mp4":
        return None
    texto = str(listado or "")
    if not texto.strip():
        return "libx264"
    for nombre in _ENCODERS_MP4:
        if re.search(r"(^|[^a-z0-9_])%s([^a-z0-9_]|$)" % re.escape(nombre), texto, re.I):
            return nombre
    raise ErrorExportar(
        "ffmpeg no tiene un encoder de MP4 usable. Probé libx264, libopenh264 y mpeg4."
    )


def listar_encoders(ejecutable, correr=None):
    """Salida de `ffmpeg -encoders`. OSError si el ejecutable no arranca."""
    argv = [str(ejecutable), "-hide_banner", "-encoders"]
    if correr is not None:
        completado = correr(argv)
        if isinstance(completado, str):
            return completado
        texto = completado.get("texto") or ""
        if completado.get("codigo") not in (0, None) and not texto.strip():
            raise OSError("ffmpeg -encoders falló")
        return texto
    try:
        completado = subprocess.run(argv, check=False, capture_output=True)
    except OSError:
        raise
    texto = ((completado.stdout or b"") + b"\n" + (completado.stderr or b"")).decode("utf-8", "replace")
    if completado.returncode != 0 and not texto.strip():
        raise OSError("ffmpeg -encoders falló")
    return texto


def comando_video(ejecutable, patron, salida, formato, fps, inicio=0, encoder=None):
    """Arma el argv. No lo ejecuta."""
    formato = str(formato or "mp4").lower().lstrip(".")
    if formato not in _VIDEO:
        raise ErrorExportar("Formato de video desconocido: %s. Usa mp4, webm o gif." % formato)
    if fps is None or int(fps) < 1:
        raise ErrorExportar("Falta el fps para armar el video. Indícalo en el prompt o en el .design.md.")
    comando = [
        str(ejecutable),
        "-y",
        "-framerate",
        str(int(fps)),
        "-start_number",
        str(int(inicio)),
        "-i",
        str(patron),
    ]
    if formato == "mp4":
        codec = encoder or "libx264"
        if codec not in _ENCODERS_MP4:
            raise ErrorExportar("Encoder de MP4 desconocido: %s." % codec)
        comando += ["-c:v", codec, "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"]
    elif formato == "webm":
        comando += ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p"]
    elif formato == "gif":
        comando += ["-loop", "0"]
    comando.append(str(salida))
    return comando


def exportar_documento(
    *,
    ruta=None,
    tipo=None,
    formatos=None,
    fps=None,
    columnas=None,
    filas=None,
    nombre=None,
    carpeta=None,
    inicio=None,
    fin=None,
    indicacion=None,
    cliente=None,
    workspace=None,
    momento=None,
    correr_ffmpeg=None,
    descubrir=None,
    listar_encoders_fn=None,
    _desde_animar=False,
):
    if not _desde_animar:
        from krita_assistant_mcp.animar import exigir_puede_ejecutar

        exigir_puede_ejecutar(comando="exportar")
    from krita_assistant_mcp import ciclo

    if cliente is None:
        cliente = ciclo._cliente_defecto()
    from krita_assistant_mcp.rutas import workspace_actual, workspace_del_documento

    workspace = workspace_del_documento(workspace or workspace_actual(), ruta)
    info = ciclo._propiedades(cliente, _etapa_exportar())
    if not info:
        raise ErrorExportar("No hay un documento abierto para exportar.")
    try:
        validar_exportacion(info.get("capas") or [])
    except ErrorReferencia:
        raise
    incluidas, excluidas = clasificar_para_render(info.get("capas") or [])
    path = ciclo._ruta_design(ruta, info, workspace)
    vista = ciclo._leer_vista(path, workspace)
    modo = _modo(tipo, vista, inicio, fin)
    from krita_assistant_mcp.animacion import resolver_fps

    fps_resuelto, origen_fps = resolver_fps(fps, vista)
    pedidos = _formatos(formatos, modo)
    if any(item in _VIDEO for item in pedidos) and fps_resuelto is None:
        raise ErrorExportar("Falta el fps para el video. Indícalo en el prompt o en el .design.md.")
    ffmpeg = None
    if any(item in _VIDEO for item in pedidos):
        ffmpeg = (descubrir or descubrir_ffmpeg)()
    carpeta_salida = _carpeta(nombre, carpeta, info, workspace)
    _rechazar_kra(carpeta_salida, info)
    numeros = _numeros(inicio, fin, modo)
    archivos = _volcar_cuadros(cliente, numeros, modo, carpeta_salida, info)
    escritos = {"cuadros": [str(archivo) for archivo in archivos]}
    meta = None
    if "spritesheet" in pedidos:
        meta = ensamblar_spritesheet(
            archivos,
            carpeta_salida / "spritesheet.png",
            carpeta_salida / "spritesheet.json",
            columnas=columnas,
            filas=filas,
            fps=fps_resuelto,
        )
        escritos["spritesheet"] = str(carpeta_salida / "spritesheet.png")
        escritos["metadata"] = str(carpeta_salida / "spritesheet.json")
    videos = []
    for formato in pedidos:
        if formato not in _VIDEO:
            continue
        destino = carpeta_salida / ("video." + formato)
        _rechazar_kra(destino, info)
        patron = str(carpeta_salida / "cuadro_%04d.png")
        encoder = None
        if formato == "mp4":
            try:
                texto_encoders = (listar_encoders_fn or listar_encoders)(ffmpeg["ejecutable"])
                encoder = elegir_encoder(texto_encoders, "mp4")
            except OSError:
                encoder = "libx264"
        argv = comando_video(
            ffmpeg["ejecutable"],
            patron,
            destino,
            formato,
            fps_resuelto,
            inicio=numeros[0],
            encoder=encoder,
        )
        (correr_ffmpeg or _correr_ffmpeg)(argv)
        videos.append({"formato": formato, "archivo": str(destino), "comando": argv, "ffmpeg": ffmpeg})
    if "png" in pedidos or "jpg" in pedidos:
        estatico = _guardar_estatico(archivos[0], carpeta_salida, pedidos, info)
        escritos.update(estatico)
    if path is not None and Path(path).is_file():
        registrar_accion(
            path,
            "/exportar",
            incluidas,
            None,
            _nota(pedidos, excluidas, indicacion),
            momento,
            workspace,
        )
    return {
        "comando": "exportar",
        "modo": modo,
        "formatos": pedidos,
        "fps": fps_resuelto,
        "origen_fps": origen_fps,
        "incluidas": incluidas,
        "excluidas": excluidas,
        "archivos": escritos,
        "spritesheet": meta,
        "videos": videos,
        "respaldo": None,
        "modifico_documento": False,
        "design": None if path is None else str(path),
        "kra": info.get("archivo"),
    }


def _etapa_exportar():
    from krita_assistant_mcp.etapas import obtener

    return obtener("exportar")


def _grilla(cantidad, columnas, filas):
    if columnas is not None and int(columnas) < 1:
        raise ErrorExportar("Las columnas del spritesheet tienen que ser al menos 1.")
    if filas is not None and int(filas) < 1:
        raise ErrorExportar("Las filas del spritesheet tienen que ser al menos 1.")
    if columnas is None and filas is None:
        columnas = max(1, math.ceil(math.sqrt(cantidad)))
        filas = max(1, math.ceil(cantidad / columnas))
    elif columnas is None:
        filas = int(filas)
        columnas = max(1, math.ceil(cantidad / filas))
    elif filas is None:
        columnas = int(columnas)
        filas = max(1, math.ceil(cantidad / columnas))
    else:
        columnas = int(columnas)
        filas = int(filas)
    if columnas * filas < cantidad:
        raise ErrorExportar("La grilla de %d×%d no cabe %d fotogramas." % (columnas, filas, cantidad))
    return columnas, filas


def _modo(tipo, vista, inicio, fin):
    if tipo:
        return modo_de(tipo)
    campos = (vista or {}).get("campos") or {}
    if campos.get("tipo"):
        return modo_de(campos.get("tipo"))
    if inicio is not None or fin is not None:
        return "animacion"
    return "dibujo"


def _formatos(formatos, modo):
    if formatos is None or formatos == "" or formatos == []:
        if modo == "animacion":
            return ["secuencia", "spritesheet", "mp4"]
        return ["png"]
    if isinstance(formatos, str):
        formatos = [parte.strip() for parte in formatos.replace("+", ",").split(",") if parte.strip()]
    salida = []
    for item in formatos:
        texto = str(item).strip().lower().lstrip(".")
        if texto in {"png", "secuencia"}:
            salida.append("secuencia" if modo == "animacion" else "png")
        elif texto in {"jpg", "jpeg"}:
            salida.append("jpg")
        elif texto in {"spritesheet", "hoja", "sprite"}:
            salida.append("spritesheet")
        elif texto == "video":
            salida.append("mp4")
        elif texto in _VIDEO:
            salida.append(texto)
        else:
            raise ErrorExportar("Formato desconocido: %s." % item)
    vistos = []
    for item in salida:
        if item not in vistos:
            vistos.append(item)
    if "spritesheet" in vistos and "secuencia" not in vistos and "jpg" not in vistos:
        vistos.insert(0, "secuencia")
    if any(item in _VIDEO for item in vistos) and "secuencia" not in vistos:
        vistos.insert(0, "secuencia")
    return vistos


def _carpeta(nombre, carpeta, info, workspace):
    try:
        base = resolver_carpeta_salida(carpeta, workspace, info, defecto="exportaciones")
    except ValueError as exc:
        raise ErrorExportar(str(exc)) from exc
    pieza = nombre or _tallo(info)
    destino = (base / pieza).resolve()
    if destino.suffix.lower() in {".kra", ".krz"}:
        raise ErrorExportar("La exportación no sobrescribe el .kra.")
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def _tallo(info):
    archivo = (info or {}).get("archivo")
    if archivo:
        return Path(archivo).stem
    return (info or {}).get("nombre") or "lienzo"


def _rechazar_kra(destino, info):
    ruta = Path(destino)
    if ruta.suffix.lower() in {".kra", ".krz"}:
        raise ErrorExportar("La exportación no sobrescribe el .kra.")
    archivo = (info or {}).get("archivo")
    if archivo and ruta.resolve() == Path(archivo).resolve():
        raise ErrorExportar("La exportación no sobrescribe el .kra original.")


def _numeros(inicio, fin, modo):
    if modo != "animacion":
        return [0]
    principio = 0 if inicio is None else int(inicio)
    ultimo = principio if fin is None else int(fin)
    if ultimo < principio:
        raise ErrorExportar("El rango de exportación está al revés.")
    return list(range(principio, ultimo + 1))


def _volcar_cuadros(cliente, numeros, modo, carpeta, info):
    ancho = int((info or {}).get("ancho") or 0)
    alto = int((info or {}).get("alto") or 0)
    tamano = max(64, min(2048, max(ancho, alto, 64)))
    archivos = []
    for numero in numeros:
        if modo == "animacion":
            bruto = cliente.llamar("captura.fotograma", {"fotograma": numero, "tamano_maximo": tamano})
        else:
            bruto = cliente.llamar("captura.lienzo", {"tamano_maximo": tamano})
        png = _png_de(bruto)
        destino = carpeta / ("cuadro_%04d.png" % numero)
        _rechazar_kra(destino, info)
        destino.write_bytes(png)
        archivos.append(destino)
    if not archivos:
        raise ErrorExportar("No se escribió ningún fotograma.")
    return archivos


def _png_de(bruto):
    if not isinstance(bruto, dict):
        raise ErrorExportar("La captura de exportación no trae PNG.")
    codificado = bruto.get("png_base64") or (bruto.get("captura") or {}).get("png_base64")
    if not codificado:
        raise ErrorExportar("La captura de exportación no trae PNG.")
    try:
        return base64.b64decode(codificado, validate=True)
    except (TypeError, ValueError) as exc:
        raise ErrorExportar("El PNG de la captura no es base64 válido.") from exc


def _guardar_estatico(origen, carpeta, pedidos, info):
    escritos = {}
    if "png" in pedidos:
        destino = carpeta / "lienzo.png"
        _rechazar_kra(destino, info)
        if Path(origen).resolve() != destino.resolve():
            destino.write_bytes(Path(origen).read_bytes())
        escritos["png"] = str(destino)
    if "jpg" in pedidos:
        if Image is None:
            raise ErrorExportar("Falta Pillow para exportar JPG.")
        destino = carpeta / "lienzo.jpg"
        _rechazar_kra(destino, info)
        with Image.open(origen) as imagen:
            imagen.convert("RGB").save(destino, "JPEG", quality=95)
        escritos["jpg"] = str(destino)
    return escritos


def _correr_ffmpeg(comando):
    completado = subprocess.run(comando, check=False, capture_output=True)
    if completado.returncode != 0:
        detalle = (completado.stderr or b"").decode("utf-8", "replace")[-400:]
        raise ErrorExportar("ffmpeg terminó con código %s. %s" % (completado.returncode, detalle.strip()))
    return {"codigo": 0}


def _nota(pedidos, excluidas, indicacion):
    texto = "formatos %s." % ", ".join(pedidos)
    if excluidas:
        texto += " Fuera del render: %s." % ", ".join(excluidas)
    if indicacion:
        texto += " " + " ".join(str(indicacion).split())
    return texto
