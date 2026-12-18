"""Batería de inspección de los 15 comandos de la v1.

Escribe, dentro de la carpeta de trabajo actual, una corrida con el reporte,
los `.kra`, los `.design.md` y las capturas de antes y después:

```text
.krita-tests/corrida_YYYY-MM-DD_HH-MM-SS/
├── reporte.md
├── archivos/
└── capturas/
```

Con Krita abierto y el complemento activo, el runner usa el puente real.
`--simulado` (o un cliente inyectado) recorre los mismos comandos sin abrir Krita.
En ese modo las capturas no salen del motor de pinceles: solo demuestran que
cada comando terminó y que el reporte enlaza archivos reales.
"""

import argparse
import base64
import os
import sys
import time
from datetime import datetime
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from krita_assistant_mcp.animar import animar_avanzar, animar_iniciar, reiniciar_animar
from krita_assistant_mcp.ciclo import ejecutar_etapa
from krita_assistant_mcp.diseno import crear_o_actualizar
from krita_assistant_mcp.etapas import COMANDOS, ErrorEtapa, nombre_etapa
from krita_assistant_mcp.puente import ErrorKrita
from krita_assistant_mcp.rutas import workspace_actual

ANCHO = 640
ALTO = 360
_PRESETS = [
    "c)_Pencil-2",
    "c)_Pencil-1_Hard",
    "d)_Ink-3_Gpen",
    "d)_Ink-2_Fineliner",
    "b)_Airbrush_Soft",
    "b)_Basic-5_Size_Opacity",
    "b)_Basic-1",
    "a)_Eraser_Circle",
    "a)_Eraser_Soft",
]
_LECTURAS = frozenset(
    {
        "ping",
        "documento.propiedades",
        "pincel.listar",
        "capa.listar",
        "captura.lienzo",
        "captura.capa",
        "captura.region",
        "captura.fotograma",
    }
)


class AdaptadorSimulado:
    """Documento en memoria con la misma forma que el puente de Krita."""

    def __init__(self):
        self.doc = None
        self.llamadas = []
        self.generacion = 0

    def llamar(self, metodo, params=None):
        params = dict(params or {})
        self.llamadas.append((metodo, params))
        if metodo == "ping":
            return {"conectado": True, "version_krita": "simulado", "documento": None}
        if metodo == "documento.crear":
            self.doc = {
                "nombre": str(params.get("nombre") or "Inspeccion"),
                "ancho": int(params.get("ancho") or ANCHO),
                "alto": int(params.get("alto") or ALTO),
                "archivo": None,
                "capas": [
                    {"nombre": "Fondo", "tipo": "paintlayer", "visible": True, "locked": False, "hijos": []},
                ],
            }
            self.generacion = 0
            return {"ok": True, "nombre": self.doc["nombre"]}
        if self.doc is None:
            raise ErrorKrita("No hay un documento abierto.", "Documento")
        if metodo == "documento.guardar":
            ruta = Path(params.get("ruta") or self.doc.get("archivo") or "")
            if ruta.suffix.lower() != ".kra":
                raise ErrorKrita("La ruta tiene que terminar en .kra.", "Documento")
            ruta.parent.mkdir(parents=True, exist_ok=True)
            self.doc["archivo"] = str(ruta)
            ruta.write_bytes(b"KRA-SIMULADO\n%d\n" % self.generacion)
            return {"ruta": str(ruta), "archivo": str(ruta)}
        if metodo == "documento.propiedades":
            return {
                "nombre": self.doc["nombre"],
                "ancho": self.doc["ancho"],
                "alto": self.doc["alto"],
                "archivo": self.doc.get("archivo"),
                "capas": [dict(capa) for capa in self.doc["capas"]],
            }
        if metodo == "documento.redimensionar":
            self.doc["ancho"] = int(params.get("ancho") or self.doc["ancho"])
            self.doc["alto"] = int(params.get("alto") or self.doc["alto"])
            self.generacion += 1
            return {"ok": True}
        if metodo == "pincel.listar":
            return {"presets": list(_PRESETS)}
        if metodo == "capa.listar":
            return {"capas": [dict(capa) for capa in self.doc["capas"]]}
        if metodo in {"captura.lienzo", "captura.capa", "captura.region", "captura.fotograma"}:
            return _captura_simulada(self.doc, self.generacion, params)
        self._anotar(metodo, params)
        if metodo not in _LECTURAS and metodo != "documento.guardar":
            self.generacion += 1
        return {"ok": True, "metodo": metodo}

    def _anotar(self, metodo, params):
        if metodo == "capa.crear_raster":
            self._capa(params.get("nombre") or "Capa", "paintlayer")
        elif metodo == "capa.crear_vector":
            self._capa(params.get("nombre") or "Capa", "vectorlayer")
        elif metodo == "capa.crear_grupo":
            self._capa(params.get("nombre") or "Grupo", "grouplayer")
        elif metodo == "capa.referencia":
            nombre = str(params.get("nombre") or "referencia")
            if not nombre.lower().startswith("referencia:"):
                nombre = "referencia: " + nombre
            self._capa(nombre, "paintlayer", visible=False, locked=True)

    def _capa(self, nombre, tipo, visible=True, locked=False):
        self.doc["capas"].append(
            {
                "nombre": str(nombre),
                "tipo": tipo,
                "visible": visible,
                "locked": locked,
                "hijos": [],
            }
        )


def parsear_comandos(texto=None):
    """None o vacío significa los quince. Acepta una lista o `boceto,huesos`."""
    if texto is None or texto == "" or texto == []:
        return list(COMANDOS)
    partes = []
    crudo = [texto] if isinstance(texto, str) else list(texto)
    for item in crudo:
        partes.extend(parte.strip() for parte in str(item).split(","))
    vistos = []
    for parte in partes:
        if not parte:
            continue
        nombre = nombre_etapa(parte)
        if nombre not in vistos:
            vistos.append(nombre)
    if not vistos:
        raise ErrorEtapa("Indica al menos un comando.")
    return vistos


def correr(comandos=None, *, simulado=False, cliente=None, workspace=None, momento=None):
    """Ejecuta la selección y devuelve la carpeta de la corrida y el resultado de cada comando."""
    nombres = parsear_comandos(comandos)
    workspace = Path(workspace).resolve() if workspace is not None else workspace_actual()
    if cliente is None:
        cliente = AdaptadorSimulado() if simulado else _cliente_real()
    simulado = bool(simulado or isinstance(cliente, AdaptadorSimulado))
    cliente.llamar("ping", {})
    momento = momento or datetime.now()
    reiniciar_animar()
    corrida = _carpeta_corrida(workspace, momento)
    archivos = corrida / "archivos"
    capturas = corrida / "capturas"
    archivos.mkdir()
    capturas.mkdir()
    resultados = []
    try:
        for nombre in nombres:
            resultados.append(
                _correr_uno(
                    nombre,
                    cliente=cliente,
                    workspace=workspace,
                    momento=momento,
                    archivos=archivos,
                    capturas=capturas,
                    corrida=corrida,
                    simulado=simulado,
                )
            )
            print("%s: %s (%.3f s)" % (nombre, resultados[-1]["estado"], resultados[-1]["duracion_s"]), flush=True)
    finally:
        reiniciar_animar()
    reporte = _escribir_reporte(corrida, workspace, resultados, simulado, momento)
    return {
        "carpeta": str(corrida),
        "reporte": str(reporte),
        "comandos": nombres,
        "resultados": resultados,
        "simulado": simulado,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="krita-assistant-probar",
        description=(
            "Ejecuta los 15 comandos de la v1 sobre casos reproducibles y escribe "
            ".krita-tests/corrida_YYYY-MM-DD_HH-MM-SS/reporte.md en la carpeta de trabajo."
        ),
    )
    parser.add_argument(
        "--simulado",
        action="store_true",
        help="No abre Krita. Recorre los comandos con un documento en memoria.",
    )
    parser.add_argument(
        "--comandos",
        default="",
        help="Subconjunto separado por comas. Ejemplo: boceto,huesos.",
    )
    args = parser.parse_args(argv)
    try:
        corrida = correr(args.comandos, simulado=args.simulado)
    except ErrorEtapa as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except ErrorKrita as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(corrida["reporte"])
    fallos = [item for item in corrida["resultados"] if item["estado"] != "ok"]
    return 1 if fallos else 0


def _cliente_real():
    from krita_assistant_mcp.flujo import cliente_por_defecto

    return cliente_por_defecto()


def _casos():
    puntos = [[80, 60, 0.35], [200, 260, 0.9], [360, 90, 0.4]]
    puntos_b = [[100, 220, 0.45], [240, 80, 0.8], [340, 240, 0.3]]
    extremos = [
        {"fotograma": 0, "puntos": puntos},
        {"fotograma": 8, "puntos": puntos_b},
    ]
    return {
        "idea": {
            "indicacion": "Zarek salta hacia la izquierda, con tinta clara y color plano.",
            "tipo": "dibujo",
            "sujeto": "Zarek en el aire, salto hacia la izquierda.",
            "estilo": "Tinta clara y color plano.",
            "proporciones": "Ocho cabezas, silueta compacta.",
            "titulo": "Zarek-salto",
            "lienzo": "640 × 360, 72 ppp",
            "preparar_lienzo": True,
            "master": "zarek",
            "crear_master": True,
        },
        "boceto": {
            "indicacion": "Gesto del salto y masas del cuerpo.",
            "tipo": "dibujo",
            "puntos": puntos,
        },
        "huesos": {
            "indicacion": "Esqueleto del salto, de perfil.",
            "tipo": "dibujo",
            "svg": '<line x1="180" y1="40" x2="180" y2="300" stroke="#222222" stroke-width="3"/>',
        },
        "volumenes": {
            "indicacion": "Maniquí de cajas sobre el salto.",
            "tipo": "dibujo",
            "svg": '<ellipse cx="180" cy="110" rx="46" ry="52" fill="none" stroke="#333333" stroke-width="2"/>',
        },
        "lineart": {
            "indicacion": "Línea limpia del salto, grosor variable.",
            "tipo": "dibujo",
            "puntos": puntos,
        },
        "color": {
            "indicacion": "Color base de la piel y de la ropa.",
            "tipo": "dibujo",
            "color": "#c47a4a",
        },
        "sombras": {
            "indicacion": "Sombra suave desde arriba a la izquierda.",
            "tipo": "dibujo",
            "puntos": [[120, 80, 0.2], [180, 200, 0.55], [160, 280, 0.3]],
            "color": "#3a2a4a",
        },
        "detalles": {
            "indicacion": "Reflejos y bordes del acabado.",
            "tipo": "dibujo",
            "puntos": [[150, 100, 0.15], [170, 130, 0.7], [190, 110, 0.25]],
        },
        "poses-clave": {
            "indicacion": "Dos extremos del salto.",
            "tipo": "animación",
            "fps": 12,
            "fotogramas": extremos,
        },
        "transicion": {
            "indicacion": "Intermedio entre los extremos, sin tocar las poses clave.",
            "tipo": "animación",
            "fps": 12,
            "modo": "dibujar",
            "claves": [0, 8],
            "fotogramas": [
                {"fotograma": 4, "puntos": [[120, 140, 0.5], [220, 160, 0.7], [300, 150, 0.4]]},
            ],
        },
        "timing": {
            "indicacion": "Ritmo en 2s entre los extremos.",
            "tipo": "animación",
            "fps": 12,
            "ritmo": "en 2s",
            "fotogramas": [0, 8],
        },
        "limpieza": {
            "indicacion": "Tinta final de los fotogramas del salto.",
            "tipo": "animación",
            "fps": 12,
            "fotogramas": extremos,
        },
        "exportar": {
            "indicacion": "Spritesheet y video del salto.",
            "tipo": "animación",
            "fps": 12,
            "inicio": 0,
            "fin": 1,
        },
        "revisar": {
            "indicacion": "Silueta del salto y coherencia con el diseño.",
        },
        "animar": {
            "etapas": ["poses-clave", "timing"],
            "indicacion": "Salto en dos poses y ritmo en 2s, con pausa entre etapas.",
            "tipo": "animación",
            "fps": 12,
            "ritmo": "en 2s",
            "fotogramas": extremos,
        },
    }


def _correr_uno(comando, *, cliente, workspace, momento, archivos, capturas, corrida, simulado):
    indice = COMANDOS.index(comando) + 1
    stem = "%02d_%s" % (indice, comando)
    kra = archivos / ("%s.kra" % stem)
    design = archivos / ("%s.design.md" % stem)
    caso = _casos()[comando]
    antes_archivos = {path.name for path in archivos.glob("*.design.md")}
    inicio = time.perf_counter()
    error = None
    producido = None
    png_antes = None
    try:
        cliente.llamar(
            "documento.crear",
            {"nombre": stem, "ancho": ANCHO, "alto": ALTO, "resolucion_ppp": 72},
        )
        cliente.llamar("documento.guardar", {"ruta": str(kra)})
        if comando != "idea":
            _preparar_diseno(design, caso, workspace, momento)
        texto_antes = _leer(design)
        png_antes = _guardar_captura(cliente, capturas / ("%s_antes.png" % stem))
        if comando == "animar":
            try:
                producido = _ejecutar_animar(caso, cliente, workspace, momento, design)
            finally:
                reiniciar_animar()
        else:
            producido = _ejecutar_comando(comando, caso, cliente, workspace, momento, design, corrida, stem, simulado)
        cliente.llamar("documento.guardar", {"ruta": str(kra)})
    except Exception as exc:
        error = exc
        try:
            cliente.llamar("documento.guardar", {"ruta": str(kra)})
        except Exception:
            pass
    png_despues = None
    try:
        png_despues = _guardar_captura(cliente, capturas / ("%s_despues.png" % stem))
    except Exception as exc:
        if error is None:
            error = exc
    duracion = time.perf_counter() - inicio
    texto_despues = _leer(design)
    extras = _extras(producido, archivos, antes_archivos)
    return {
        "comando": comando,
        "indice": indice,
        "stem": stem,
        "estado": "error" if error else "ok",
        "duracion_s": duracion,
        "respaldos": _respaldos(producido),
        "diseno": _cambio_diseno(texto_antes, texto_despues),
        "kra": kra if kra.is_file() else None,
        "design": design if design.is_file() else None,
        "antes": png_antes,
        "despues": png_despues,
        "extras": extras,
        "error": None if error is None else "%s: %s" % (type(error).__name__, error),
        "detalle": _detalle(comando, producido),
    }


def _preparar_diseno(design, caso, workspace, momento):
    cambios = {
        "sujeto": caso.get("indicacion") or "",
        "tipo": caso.get("tipo") or "dibujo",
        "lienzo": "640 × 360, 72 ppp",
    }
    if caso.get("fps") is not None:
        cambios["fps"] = str(caso["fps"])
    crear_o_actualizar(design, cambios, workspace, momento)


def _ejecutar_comando(comando, caso, cliente, workspace, momento, design, corrida, stem, simulado):
    pedido = {clave: valor for clave, valor in caso.items() if valor is not None}
    pedido.update(ruta=str(design), cliente=cliente, workspace=workspace, momento=momento)
    if comando == "exportar":
        pedido["carpeta"] = str(corrida / "exportacion")
        pedido["nombre_salida"] = stem
        if simulado:
            from krita_assistant_mcp.exportar import exportar_documento

            return exportar_documento(
                ruta=pedido["ruta"],
                tipo=pedido.get("tipo"),
                fps=pedido.get("fps"),
                inicio=pedido.get("inicio"),
                fin=pedido.get("fin"),
                indicacion=pedido.get("indicacion"),
                nombre=pedido["nombre_salida"],
                carpeta=pedido["carpeta"],
                cliente=cliente,
                workspace=workspace,
                momento=momento,
                descubrir=lambda: {"ejecutable": "ffmpeg-simulado", "origen": "simulado"},
                correr_ffmpeg=_correr_ffmpeg_simulado,
            )
    return ejecutar_etapa(comando, **pedido)


def _ejecutar_animar(caso, cliente, workspace, momento, design):
    pedido = {clave: valor for clave, valor in caso.items() if valor is not None}
    etapas = list(pedido.pop("etapas"))
    pedido["ruta"] = str(design)
    respuestas = []
    respuesta = animar_iniciar(etapas, cliente=cliente, workspace=workspace, momento=momento, **pedido)
    respuestas.append(respuesta)
    while respuesta.get("estado") == "esperando_aprobacion" and len(respuestas) <= len(etapas) + 1:
        respuesta = animar_avanzar(
            respuesta.get("approval_token"),
            cliente=cliente,
            workspace=workspace,
            momento=momento,
            **pedido,
        )
        respuestas.append(respuesta)
    if respuestas[-1].get("estado") != "completada":
        raise ErrorEtapa("La sesión /animar de la inspección no llegó a cerrarse.")
    return respuestas


def _correr_ffmpeg_simulado(comando):
    destino = Path(comando[-1])
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(b"SIMULADO")
    return {"codigo": 0}


def _captura_simulada(doc, generacion, params):
    imagen = Image.new("RGB", (doc["ancho"], doc["alto"]), (252, 248, 242))
    draw = ImageDraw.Draw(imagen)
    ancho = min(doc["ancho"] - 8, 24 + generacion * 18)
    draw.rectangle([8, 8, 8 + max(ancho, 8), 28], fill=(32, 48 + (generacion * 20) % 180, 72))
    buffer = BytesIO()
    imagen.save(buffer, "PNG")
    datos = buffer.getvalue()
    captura = {
        "png_base64": base64.b64encode(datos).decode("ascii"),
        "mime": "image/png",
        "ancho": imagen.width,
        "alto": imagen.height,
        "origen": "documento",
        "lienzo": {"ancho": doc["ancho"], "alto": doc["alto"]},
    }
    if params.get("fotograma") is not None:
        captura["fotograma"] = params["fotograma"]
    return captura


def _guardar_captura(cliente, destino):
    bruto = cliente.llamar("captura.lienzo", {"tamano_maximo": 1280})
    codificado = bruto.get("png_base64") if isinstance(bruto, dict) else None
    if not codificado:
        raise ErrorKrita("La captura no trae PNG.", "Captura")
    datos = base64.b64decode(codificado, validate=True)
    if not datos.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ErrorKrita("La captura no es un PNG.", "Captura")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(datos)
    return destino


def _carpeta_corrida(workspace, momento):
    base = workspace / ".krita-tests"
    base.mkdir(parents=True, exist_ok=True)
    nombre = "corrida_" + momento.strftime("%Y-%m-%d_%H-%M-%S")
    destino = base / nombre
    indice = 2
    while destino.exists():
        destino = base / ("%s-%d" % (nombre, indice))
        indice += 1
    destino.mkdir()
    return destino


def _leer(path):
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return None


def _cambio_diseno(antes, despues):
    if antes is None and despues is None:
        return "sin archivo"
    if antes is None and despues is not None:
        return "creado"
    if antes is not None and despues is None:
        return "eliminado"
    if antes == despues:
        return "sin cambios"
    return "actualizado"


def _respaldos(producido):
    hallados = []
    vistos = set()

    def visitar(valor):
        if isinstance(valor, dict):
            respaldo = valor.get("respaldo")
            if isinstance(respaldo, str) and respaldo:
                clave = str(Path(respaldo).resolve()) if Path(respaldo).exists() else respaldo
                if clave not in vistos:
                    vistos.add(clave)
                    hallados.append(respaldo)
            for item in valor.values():
                if isinstance(item, (dict, list)):
                    visitar(item)
        elif isinstance(valor, list):
            for item in valor:
                visitar(item)

    visitar(producido)
    return hallados


def _extras(producido, archivos, antes):
    rutas = []
    if isinstance(producido, dict):
        archivos_cmd = producido.get("archivos") or {}
        if isinstance(archivos_cmd, dict):
            for clave in ("spritesheet", "metadata", "png", "jpg"):
                if archivos_cmd.get(clave):
                    rutas.append(Path(archivos_cmd[clave]))
            for cuadro in archivos_cmd.get("cuadros") or []:
                rutas.append(Path(cuadro))
        for video in producido.get("videos") or []:
            if isinstance(video, dict) and video.get("archivo"):
                rutas.append(Path(video["archivo"]))
    for path in sorted(archivos.glob("master-*.design.md")):
        if path.name not in antes:
            rutas.append(path)
    vistos = set()
    salida = []
    for path in rutas:
        if not path.is_file():
            continue
        clave = str(path.resolve())
        if clave in vistos:
            continue
        vistos.add(clave)
        salida.append(path)
    return salida


def _detalle(comando, producido):
    if comando != "animar" or not isinstance(producido, list) or not producido:
        return ""
    etapas = producido[0].get("etapas") or []
    return "Pausa por token entre %s." % ", ".join("/%s" % etapa for etapa in etapas)


def _escribir_reporte(corrida, workspace, resultados, simulado, momento):
    lineas = [
        "# Inspección manual",
        "",
        "Corrida del %s. Cada caso abre un documento nuevo de %d×%d y lo guarda en `archivos/`."
        % (momento.strftime("%Y-%m-%d %H:%M:%S"), ANCHO, ALTO),
        "Modo: %s." % ("simulado, sin el motor de pinceles de Krita" if simulado else "Krita, con el complemento activo"),
        "",
        "| Comando | Estado | Duración | Respaldo en `.krita-backups/` | Cambios en `.design.md` |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for item in resultados:
        lineas.append(
            "| %s | %s | %s | %s | %s |"
            % (
                item["comando"],
                item["estado"],
                "%.3f s" % item["duracion_s"],
                _celda(_texto_respaldos(item, corrida, workspace)),
                item["diseno"],
            )
        )
    lineas.append("")
    for item in resultados:
        lineas.extend(_seccion(item, corrida, workspace))
    destino = corrida / "reporte.md"
    destino.write_text("\n".join(lineas).rstrip() + "\n", encoding="utf-8")
    return destino


def _seccion(item, corrida, workspace):
    lineas = [
        "## %02d. %s" % (item["indice"], item["comando"]),
        "",
        "Estado: %s. Duración: %.3f s." % (item["estado"], item["duracion_s"]),
        "",
        "Respaldo: %s" % (_texto_respaldos(item, corrida, workspace) or "ninguno"),
        "",
        "Cambios en `.design.md`: %s." % item["diseno"],
        "",
    ]
    if item.get("detalle"):
        lineas.extend([item["detalle"], ""])
    if item.get("error"):
        lineas.extend(["Error: %s" % " ".join(str(item["error"]).split()), ""])
    if item.get("antes"):
        lineas.extend(["![antes](%s)" % _relativo(corrida, item["antes"]), ""])
    if item.get("despues"):
        lineas.extend(["![después](%s)" % _relativo(corrida, item["despues"]), ""])
    if item.get("kra"):
        lineas.append("Archivo: [%s](%s)" % (item["kra"].name, _relativo(corrida, item["kra"])))
        lineas.append("")
    if item.get("design"):
        lineas.append("Diseño: [%s](%s)" % (item["design"].name, _relativo(corrida, item["design"])))
        lineas.append("")
    for extra in item.get("extras") or []:
        lineas.append("También: [%s](%s)" % (extra.name, _relativo(corrida, extra)))
    if item.get("extras"):
        lineas.append("")
    return lineas


def _texto_respaldos(item, corrida, workspace):
    if not item.get("respaldos"):
        return "—"
    piezas = []
    for respaldo in item["respaldos"]:
        path = Path(respaldo)
        visible = _relativo(workspace, path)
        if not visible.startswith(".krita-backups/"):
            visible = ".krita-backups/" + path.name
        if path.is_file():
            piezas.append("[%s](%s)" % (visible, _relativo(corrida, path)))
        else:
            piezas.append(visible)
    return ", ".join(piezas)


def _relativo(base, destino):
    return Path(os.path.relpath(Path(destino).resolve(), Path(base).resolve())).as_posix()


def _celda(texto):
    return " ".join(str(texto).replace("|", "/").split()) or "—"


if __name__ == "__main__":
    raise SystemExit(main())
