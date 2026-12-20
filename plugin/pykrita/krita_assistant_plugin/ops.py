"""Operaciones de Krita del corte 1. Corre en el hilo de la interfaz.

Adaptado de KritaPilot (MIT), copyright (c) 2026 KritaPilot contributors.
https://github.com/jowinjohnchemban/kritapilot
El texto de la licencia MIT está en LICENSE.

El trazo usa Node.paintPath (un paso nativo). Instant Preview se apaga
mientras dura: con ella activa, el trazo en alta resolución queda pendiente
y un waitForDone bloqueante congela Krita.
"""

import base64
import time

from krita import Krita, ManagedColor

try:
    from PyQt6.QtCore import QBuffer, QCoreApplication, QEventLoop, QIODevice, QPointF
    from PyQt6.QtGui import QColor, QImage, QPainterPath
    from PyQt6.QtWidgets import QAbstractItemView
except ImportError:
    from PyQt5.QtCore import QBuffer, QCoreApplication, QEventLoop, QIODevice, QPointF
    from PyQt5.QtGui import QColor, QImage, QPainterPath
    from PyQt5.QtWidgets import QAbstractItemView

from .errores import ErrorPuente
from .history import PILA
from .pinceles import PresetAmbiguo, PresetAusente, buscar_preset
from .validacion import validar_captura, validar_trazo
PRESETS_BOCETO = ("c) Pencil-2", "c)_Pencil-2", "c) Pencil-1 Hard", "c)_Pencil-1_Hard", "b) Basic-1", "b)_Basic-1")


def _enum(owner, grupo, miembro):
    contenedor = getattr(owner, grupo, None)
    if contenedor is not None and hasattr(contenedor, miembro):
        return getattr(contenedor, miembro)
    return getattr(owner, miembro)


try:
    from PyQt6.QtCore import Qt as _Qt
except ImportError:
    from PyQt5.QtCore import Qt as _Qt

_SIN_ENTRADA = _enum(QEventLoop, "ProcessEventsFlag", "ExcludeUserInputEvents")
_ESCRITURA = _enum(QIODevice, "OpenModeFlag", "WriteOnly")
_ARGB = _enum(QImage, "Format", "Format_ARGB32")
_KEEP = _enum(_Qt, "AspectRatioMode", "KeepAspectRatio")
_SUAVE = _enum(_Qt, "TransformationMode", "SmoothTransformation")


def esperar_lienzo_libre(doc, timeout=120.0):
    """Espera con el bucle de eventos vivo. waitForDone bloqueante no termina si Instant Preview dejó un trazo pendiente."""
    if not hasattr(doc, "tryBarrierLock"):
        doc.waitForDone()
        return
    limite = time.monotonic() + timeout
    while not doc.tryBarrierLock():
        if time.monotonic() > limite:
            raise ErrorPuente("Krita sigue ocupado con la operación anterior. Espera un momento y vuelve a intentar.")
        QCoreApplication.processEvents(_SIN_ENTRADA, 20)
        time.sleep(0.003)
    doc.unlock()


def _documento():
    doc = Krita.instance().activeDocument()
    if doc is None:
        raise ErrorPuente("No hay un documento activo en Krita.")
    return doc


def _id_doc(doc):
    try:
        return str(doc.rootNode().uniqueId().toString())
    except Exception:
        return str(id(doc))


def estado_historial():
    """(indice actual, nombres) leídos del docker History, o None si no está."""
    for _ in range(3):
        QCoreApplication.processEvents(_SIN_ENTRADA)
    vista = None
    for docker in Krita.instance().dockers():
        if docker.objectName() != "History":
            continue
        for hijo in docker.findChildren(QAbstractItemView):
            if hijo.model() is not None:
                vista = hijo
                break
    if vista is None:
        return None
    modelo = vista.model()
    nombres = [str(modelo.data(modelo.index(i, 0))) for i in range(modelo.rowCount())]
    seleccion = vista.selectionModel()
    if seleccion is not None and seleccion.currentIndex().isValid():
        actual = seleccion.currentIndex().row()
    else:
        actual = len(nombres) - 1
    return actual, nombres


def _caminar(nodo):
    for hijo in nodo.childNodes():
        yield hijo
        yield from _caminar(hijo)


def _buscar_capa(doc, nombre):
    coinciden = [nodo for nodo in _caminar(doc.rootNode()) if nodo.name() == nombre]
    if len(coinciden) > 1:
        raise ErrorPuente("Hay varias capas llamadas %r. Renombra una para poder seleccionarla." % nombre)
    return coinciden[0] if coinciden else None


def _vista(doc):
    ventana = Krita.instance().activeWindow()
    if ventana is None:
        raise ErrorPuente("Krita no tiene una ventana abierta.")
    vista = ventana.activeView()
    if vista is None or vista.document() != doc:
        candidata = None
        for otra in ventana.views():
            if otra.document() == doc:
                candidata = otra
                break
        vista = candidata or ventana.addView(doc)
        ventana.showView(vista)
    return vista


def _apagar_vista_instantanea():
    """Apaga Instant Preview (nivel de detalle) y devuelve la acción si había que restaurarla."""
    try:
        accion = Krita.instance().action("level_of_detail_mode")
    except Exception:
        return None
    if accion is not None and accion.isCheckable() and accion.isChecked():
        accion.setChecked(False)
        return accion
    return None


def _png_base64(imagen):
    if imagen is None or imagen.isNull():
        raise ErrorPuente("Krita no devolvió una imagen del lienzo.")
    buffer = QBuffer()
    if not buffer.open(_ESCRITURA):
        raise ErrorPuente("No se pudo preparar el buffer de la captura.")
    try:
        guardado = imagen.save(buffer, "PNG")
    except TypeError:
        guardado = imagen.save(buffer, b"PNG")
    if not guardado:
        raise ErrorPuente("Krita no pudo codificar la captura como PNG.")
    datos = bytes(buffer.data())
    return base64.b64encode(datos).decode("ascii"), imagen.width(), imagen.height()


def _escalar(imagen, tamano_maximo):
    if max(imagen.width(), imagen.height()) <= tamano_maximo:
        return imagen
    return imagen.scaled(tamano_maximo, tamano_maximo, _KEEP, _SUAVE)


def _capturar_documento(doc, tamano_maximo):
    ancho, alto = doc.width(), doc.height()
    if ancho < 1 or alto < 1:
        raise ErrorPuente("El documento no tiene tamaño.")
    imagen = doc.projection(0, 0, ancho, alto)
    if imagen is None or imagen.isNull():
        raise ErrorPuente("Krita no devolvió la proyección del documento.")
    return _png_base64(_escalar(imagen.copy(), tamano_maximo))


def _capturar_capa(doc, tamano_maximo):
    nodo = doc.activeNode()
    if nodo is None:
        raise ErrorPuente("No hay una capa activa.")
    ancho, alto = doc.width(), doc.height()
    imagen = None
    if doc.colorModel() == "RGBA" and doc.colorDepth() == "U8" and hasattr(nodo, "projectionPixelData"):
        crudo = bytes(nodo.projectionPixelData(0, 0, ancho, alto))
        if len(crudo) == ancho * alto * 4:
            imagen = QImage(crudo, ancho, alto, ancho * 4, _ARGB).copy()
    if imagen is None or imagen.isNull():
        imagen = nodo.thumbnail(min(ancho, tamano_maximo), min(alto, tamano_maximo))
    return _png_base64(_escalar(imagen, tamano_maximo)), nodo.name()


def _paquete_captura(doc, origen, tamano_maximo):
    esperar_lienzo_libre(doc)
    capa = None
    if origen == "capa":
        (png, ancho, alto), capa = _capturar_capa(doc, tamano_maximo)
    else:
        png, ancho, alto = _capturar_documento(doc, tamano_maximo)
    return {
        "png_base64": png,
        "ancho": ancho,
        "alto": alto,
        "origen": origen,
        "lienzo": {"ancho": doc.width(), "alto": doc.height()},
        "capa": capa,
    }


def ping(_params):
    app = Krita.instance()
    doc = app.activeDocument()
    documento = None
    if doc is not None:
        nodo = doc.activeNode()
        documento = {
            "nombre": doc.name() or "",
            "archivo": doc.fileName() or None,
            "ancho": doc.width(),
            "alto": doc.height(),
            "modelo_color": doc.colorModel(),
            "profundidad": doc.colorDepth(),
            "capa_activa": None if nodo is None else nodo.name(),
        }
    return {"conectado": True, "version_krita": app.version(), "documento": documento}


def capturar(params):
    try:
        origen, tamano = validar_captura(params.get("origen", "documento"), params.get("tamano_maximo", 1280))
    except ValueError as exc:
        raise ErrorPuente(str(exc)) from exc
    return _paquete_captura(_documento(), origen, tamano)


def _asegurar_capa(doc, nombre):
    nodo = _buscar_capa(doc, nombre)
    creada = False
    if nodo is None:
        nodo = doc.createNode(nombre, "paintlayer")
        if nodo is None:
            raise ErrorPuente("Krita no pudo crear la capa raster.")
        doc.rootNode().addChildNode(nodo, None)
        creada = True
    if nodo.type() != "paintlayer":
        raise ErrorPuente("La capa %r es de tipo %s. El trazo necesita una capa raster." % (nombre, nodo.type()))
    if nodo.locked():
        raise ErrorPuente("La capa %r está bloqueada." % nombre)
    if hasattr(nodo, "paintAbility") and nodo.paintAbility() not in ("PAINT", ""):
        raise ErrorPuente("La capa %r no admite pintura." % nombre)
    doc.setActiveNode(nodo)
    return nodo, creada


def _preset(nombre):
    presets = Krita.instance().resources("preset")
    if nombre:
        try:
            vivo = buscar_preset(nombre, list(presets.keys()))
        except (PresetAusente, PresetAmbiguo) as exc:
            raise ErrorPuente(str(exc)) from exc
        return presets[vivo], vivo
    for candidato in PRESETS_BOCETO:
        try:
            vivo = buscar_preset(candidato, list(presets.keys()))
        except (PresetAusente, PresetAmbiguo):
            continue
        return presets[vivo], vivo
    return None, None


def _ruta(puntos):
    camino = QPainterPath(QPointF(puntos[0][0], puntos[0][1]))
    if len(puntos) < 3:
        camino.lineTo(QPointF(puntos[1][0], puntos[1][1]))
        return camino
    extendidos = [puntos[0]] + puntos + [puntos[-1]]
    for i in range(1, len(extendidos) - 2):
        x0, y0 = extendidos[i - 1]
        x1, y1 = extendidos[i]
        x2, y2 = extendidos[i + 1]
        x3, y3 = extendidos[i + 2]
        camino.cubicTo(
            QPointF(x1 + (x2 - x0) / 6.0, y1 + (y2 - y0) / 6.0),
            QPointF(x2 - (x3 - x1) / 6.0, y2 - (y3 - y1) / 6.0),
            QPointF(x2, y2),
        )
    return camino


def _guardar_pincel(vista):
    return (
        vista.currentBrushPreset(),
        vista.brushSize(),
        vista.foregroundColor(),
        vista.paintingOpacity(),
        vista.eraserMode(),
    )


def _restaurar_pincel(vista, guardado):
    preset, tamano, color, opacidad, borrador = guardado
    if preset is not None:
        vista.setCurrentBrushPreset(preset)
    vista.setBrushSize(tamano)
    if color is not None:
        vista.setForeGroundColor(color)
    vista.setPaintingOpacity(opacidad)
    vista.setEraserMode(borrador)


def pintar(params):
    datos = validar_trazo(params)
    doc = _documento()
    antes = estado_historial()
    vista = _vista(doc)
    nodo = None
    creada = False
    guardado = None
    preview = None
    preset = None
    nombre_preset = None
    captura = None
    aviso_captura = None
    try:
        preset, nombre_preset = _preset(datos["preset"])
        nodo, creada = _asegurar_capa(doc, datos["nombre_capa"])
        guardado = _guardar_pincel(vista)
        preview = _apagar_vista_instantanea()
        if preset is not None:
            vista.setCurrentBrushPreset(preset)
        vista.setBrushSize(datos["tamano"])
        vista.setPaintingOpacity(datos["opacidad"])
        vista.setEraserMode(False)
        vista.setForeGroundColor(ManagedColor.fromQColor(QColor(datos["color"]), vista.canvas()))
        esperar_lienzo_libre(doc)
        nodo.paintPath(_ruta(datos["puntos"]), "ForegroundColor", "None")
        esperar_lienzo_libre(doc)
        if datos["incluir_captura"]:
            try:
                captura = _paquete_captura(doc, "documento", 1280)
            except ErrorPuente as exc:
                aviso_captura = str(exc)
    finally:
        if guardado is not None:
            _restaurar_pincel(vista, guardado)
        if preview is not None:
            preview.setChecked(True)
        descripcion = (
            "capa nueva %s y trazo" % datos["nombre_capa"] if creada else "trazo en %s" % datos["nombre_capa"]
        )
        pasos = PILA.anotar(_id_doc(doc), antes, estado_historial(), descripcion, pasos_emitidos=1)
    return {
        "capa": datos["nombre_capa"],
        "capa_creada": creada,
        "pasos_nativos": pasos,
        "trazos": 1,
        "preset": nombre_preset,
        "oculta": nodo is not None and not nodo.visible(),
        "captura": captura,
        "aviso_captura": aviso_captura,
    }


def _pasos_nativos(accion, cantidad, doc):
    for _ in range(cantidad):
        comando = Krita.instance().action(accion)
        if comando is None or not comando.isEnabled():
            raise ErrorPuente("Krita no tiene nada que deshacer.")
        comando.trigger()
        esperar_lienzo_libre(doc)
        for _ in range(3):
            QCoreApplication.processEvents(_SIN_ENTRADA, 20)


def deshacer(_params):
    doc = _documento()
    _vista(doc)
    op = PILA.tomar(_id_doc(doc), estado_historial())
    if op is None:
        _pasos_nativos("edit_undo", 1, doc)
        return {
            "modo": "nativo",
            "pasos": 1,
            "mensaje": "No había un paso de IA en la pila. Se deshizo un paso del historial nativo de Krita.",
        }
    _pasos_nativos("edit_undo", op["pasos"], doc)
    return {
        "modo": "pila",
        "pasos": op["pasos"],
        "mensaje": "Se deshizo el último paso de IA (%s)." % op["descripcion"],
    }


def despachar(metodo, params):
    funciones = {
        "ping": ping,
        "lienzo.capturar": capturar,
        "trazo.pintar": pintar,
        "historial.deshacer": deshacer,
    }
    if not isinstance(params, dict):
        raise ErrorPuente("Los parámetros deben ser un objeto.")
    funcion = funciones.get(metodo)
    if funcion is None:
        from .comandos import despachar_comando

        return despachar_comando(metodo, params)
    return funcion(params)
