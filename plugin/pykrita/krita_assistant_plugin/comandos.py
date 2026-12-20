"""Handlers de Krita de la etapa 2. Corren en el hilo de la interfaz.

Adaptado de KritaPilot (MIT), copyright (c) 2026 KritaPilot contributors.
https://github.com/jowinjohnchemban/kritapilot
El texto de la licencia MIT está en LICENSE.

`trazo.linea` y `trazo.tinta` usan Node.paintLine (un paso nativo por tramo).
`trazo.pintar`, en ops.py, sigue en Node.paintPath (un solo Ctrl+Z). Los dos
apagan Instant Preview mientras dure el trazo y esperan a que el lienzo quede
libre. No hay generación de imágenes ni ejecución de código arbitrario.
"""

import json
import math
import re

from krita import Krita, ManagedColor, Selection

try:
    from PyQt6.QtCore import QByteArray, QPoint, QPointF, QRectF
    from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
except ImportError:
    from PyQt5.QtCore import QByteArray, QPoint, QPointF, QRectF
    from PyQt5.QtGui import QColor, QImage, QPainter, QPainterPath, QPen

from .catalogo import TODOS
from .documento_info import datos_tiempo
from .errores import ErrorPuente
from .history import registrar
from .pinceles import buscar_preset, PresetAmbiguo, PresetAusente
from .rutas_export import carpeta_exportacion
from .svg_lienzo import ajustar_svg_a_lienzo
from .ops import (
    _ARGB,
    _apagar_vista_instantanea,
    _buscar_capa,
    _documento,
    _enum,
    _escalar,
    _guardar_pincel,
    _id_doc,
    _png_base64,
    _restaurar_pincel,
    _vista,
    esperar_lienzo_libre,
    estado_historial,
)
from .pixeles import alpha_mask, dilate, mask_and_not, median_cut, paint_mask, quantize, swap_colors, tile_grid, used_colors
from .referencias import nombre_referencia, preparar, validar_exportacion

_SVG_PELIGRO = re.compile(r"<!DOCTYPE|<!ENTITY|<\s*script", re.I)
_HREF_EXTERNO = re.compile(r"(?:xlink:)?href\s*=\s*[\"']\s*(?!#|data:)", re.I)
_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_ALPHA8 = _enum(QImage, "Format", "Format_Alpha8")
ACCIONES_CLAVE = {"insertar": "add_blank_frame", "copiar": "add_duplicate_frame", "borrar": "remove_frames"}
CEBOLLA = {"fotogramas_previos": "previousFrames", "fotogramas_siguientes": "nextFrames", "opacidad": "opacity"}


def _qt():
    try:
        from PyQt6.QtCore import Qt
    except ImportError:
        from PyQt5.QtCore import Qt
    return Qt


def _uid(nodo):
    try:
        return str(nodo.uniqueId().toString()).strip("{}")
    except Exception:
        return nodo.name()


def _info(nodo, profundo=False):
    try:
        caja = nodo.bounds()
        limites = [caja.x(), caja.y(), caja.width(), caja.height()]
    except Exception:
        limites = None
    datos = {
        "id": _uid(nodo),
        "nombre": nodo.name(),
        "tipo": nodo.type(),
        "visible": bool(nodo.visible()),
        "locked": bool(nodo.locked()),
        "opacidad": round(nodo.opacity() / 255.0, 3),
        "modo_fusion": nodo.blendingMode(),
        "limites": limites,
    }
    if profundo:
        datos["hijos"] = [_info(hijo, True) for hijo in nodo.childNodes()]
    return datos


def _arbol(doc):
    return [_info(hijo, True) for hijo in doc.rootNode().childNodes() if hijo.type() != "selectionmask"]


def _doc_breve(doc):
    return {
        "nombre": doc.name() or "",
        "archivo": doc.fileName() or None,
        "ancho": doc.width(),
        "alto": doc.height(),
        "resolucion_ppp": doc.xRes(),
    }


def _entero(params, clave, defecto=None, minimo=None, maximo=None):
    valor = params.get(clave, defecto)
    if valor is None:
        raise ErrorPuente("Falta el parámetro %r." % clave)
    try:
        numero = int(round(float(valor)))
    except (TypeError, ValueError) as exc:
        raise ErrorPuente("%r tiene que ser un número." % clave) from exc
    if minimo is not None and numero < minimo:
        raise ErrorPuente("%r tiene que ser >= %s." % (clave, minimo))
    if maximo is not None and numero > maximo:
        raise ErrorPuente("%r tiene que ser <= %s." % (clave, maximo))
    return numero


def _qcolor(valor, defecto="#000000"):
    texto = str(valor if valor is not None else defecto).strip()
    if not _COLOR.match(texto):
        raise ErrorPuente("El color debe ser #RGB, #RRGGBB o #RRGGBBAA.")
    if len(texto) == 4:
        texto = "#" + "".join(caracter * 2 for caracter in texto[1:])
    color = QColor(texto)
    if not color.isValid():
        raise ErrorPuente("Color inválido.")
    return color


def _hex_a_rgba(valor, defecto="#000000"):
    color = _qcolor(valor, defecto)
    return (color.red(), color.green(), color.blue(), color.alpha())


def _encontrar(doc, ref):
    if ref in (None, "", "activa"):
        nodo = doc.activeNode()
        if nodo is None:
            raise ErrorPuente("No hay una capa activa.")
        return nodo
    ref = str(ref).strip()
    if ref in ("", "activa"):
        return _encontrar(doc, "activa")
    vistos = []
    marcas = set()
    for nodo in _caminar(doc.rootNode()):
        if nodo.name() == ref or _uid(nodo) == ref.strip("{}"):
            marca = id(nodo)
            if marca not in marcas:
                marcas.add(marca)
                vistos.append(nodo)
    if len(vistos) > 1:
        raise ErrorPuente("Hay varias capas llamadas %r. Usa el id de capa.listar." % ref)
    if not vistos:
        raise ErrorPuente("No hay una capa %r." % ref)
    return vistos[0]


def _caminar(nodo):
    for hijo in nodo.childNodes():
        yield hijo
        yield from _caminar(hijo)


def _con_historial(doc, comando, accion, pasos_emitidos=None):
    antes = estado_historial()
    try:
        resultado = accion()
    finally:
        info = registrar(_id_doc(doc), antes, estado_historial(), comando, pasos_emitidos=pasos_emitidos)
    if isinstance(resultado, dict):
        resultado = dict(resultado)
        resultado.setdefault("pasos_nativos", info["pasos_nativos"])
        resultado["comando"] = comando
    return resultado


def _refrescar(doc):
    esperar_lienzo_libre(doc)
    if hasattr(doc, "refreshProjection"):
        doc.refreshProjection()
    esperar_lienzo_libre(doc)


def _seleccion_lienzo(doc):
    seleccion = Selection()
    seleccion.select(0, 0, doc.width(), doc.height(), 255)
    return seleccion


def _filtro_krita(nombre, parametros):
    if isinstance(parametros, str) and parametros.strip():
        try:
            parametros = json.loads(parametros)
        except ValueError as exc:
            raise ErrorPuente("«parametros» no es JSON.") from exc
    filtro = Krita.instance().filter(str(nombre))
    if filtro is None:
        raise ErrorPuente("Filtro desconocido: %s." % nombre)
    if parametros:
        if not isinstance(parametros, dict):
            raise ErrorPuente("«parametros» tiene que ser un objeto.")
        configuracion = filtro.configuration()
        for clave, valor in parametros.items():
            if isinstance(valor, (dict, list)):
                raise ErrorPuente("El parámetro %r del filtro tiene que ser texto, número o booleano." % clave)
            configuracion.setProperty(str(clave), valor)
        filtro.setConfiguration(configuracion)
    return filtro


def _nuevo_nodo(doc, tipo, nombre, params):
    if tipo in ("paintlayer", "vectorlayer", "grouplayer"):
        nodo = doc.createNode(nombre, tipo)
        if nodo is None and tipo == "vectorlayer" and hasattr(doc, "createVectorLayer"):
            nodo = doc.createVectorLayer(nombre)
        return nodo
    if tipo == "filterlayer":
        if not params.get("filtro"):
            raise ErrorPuente("La capa de filtro necesita «filtro».")
        return doc.createFilterLayer(
            nombre, _filtro_krita(params["filtro"], params.get("parametros")), _seleccion_lienzo(doc)
        )
    if tipo == "filtermask":
        if not params.get("filtro"):
            raise ErrorPuente("La máscara de filtro necesita «filtro».")
        return doc.createFilterMask(
            nombre,
            _filtro_krita(params["filtro"], params.get("parametros")),
            doc.selection() or _seleccion_lienzo(doc),
        )
    if tipo == "transparencymask":
        mascara = doc.createTransparencyMask(nombre)
        if mascara is not None and hasattr(mascara, "setSelection"):
            mascara.setSelection(doc.selection() or _seleccion_lienzo(doc))
        return mascara
    raise ErrorPuente("Tipo de capa no soportado: %s." % tipo)


def _padre(doc, params, mascara=False):
    if params.get("padre"):
        padre = _encontrar(doc, params["padre"])
    elif mascara:
        padre = _encontrar(doc, params.get("capa") or "activa")
    else:
        padre = doc.rootNode()
    if mascara and padre.type() not in ("paintlayer", "grouplayer", "vectorlayer", "filllayer", "clonelayer"):
        raise ErrorPuente("La máscara tiene que colgar de una capa, no de un %s." % padre.type())
    if not mascara and padre != doc.rootNode() and padre.type() != "grouplayer":
        raise ErrorPuente("El padre tiene que ser un grupo.")
    return padre


def _crear(doc, tipo, params, mascara=False):
    nombre = str(params.get("nombre") or "Capa")[:120]
    nodo = _nuevo_nodo(doc, tipo, nombre, params)
    if nodo is None:
        raise ErrorPuente("Krita no pudo crear la capa %s." % tipo)
    _padre(doc, params, mascara).addChildNode(nodo, None)
    doc.setActiveNode(nodo)
    _refrescar(doc)
    return _info(nodo, False)


def _capa_pintable(doc, ref, crear=False, nombre="Capa"):
    if ref in (None, "", "activa") and not crear:
        nodo = _encontrar(doc, "activa")
    elif ref not in (None, "", "activa"):
        try:
            nodo = _buscar_capa(doc, ref) if _buscar_capa else None
        except ErrorPuente:
            nodo = None
        if nodo is None:
            coinciden = [item for item in _caminar(doc.rootNode()) if item.name() == ref]
            if len(coinciden) > 1:
                raise ErrorPuente("Hay varias capas llamadas %r." % ref)
            nodo = coinciden[0] if coinciden else None
        if nodo is None and not crear:
            raise ErrorPuente("No hay una capa %r." % ref)
        if nodo is None:
            nodo = doc.createNode(str(ref)[:120], "paintlayer")
            if nodo is None:
                raise ErrorPuente("Krita no pudo crear la capa raster.")
            doc.rootNode().addChildNode(nodo, None)
    elif crear:
        nodo = doc.createNode(nombre[:120], "paintlayer")
        if nodo is None:
            raise ErrorPuente("Krita no pudo crear la capa raster.")
        doc.rootNode().addChildNode(nodo, None)
    else:
        nodo = _encontrar(doc, "activa")
    if nodo.type() != "paintlayer":
        raise ErrorPuente("La capa %r es %s. Hace falta una capa raster." % (nodo.name(), nodo.type()))
    if nodo.locked():
        raise ErrorPuente("La capa %r está bloqueada." % nodo.name())
    doc.setActiveNode(nodo)
    return nodo


def _poner_pincel(vista, params):
    if params.get("preset"):
        presets = Krita.instance().resources("preset")
        try:
            nombre = buscar_preset(params["preset"], list(presets.keys()))
        except (PresetAusente, PresetAmbiguo) as exc:
            raise ErrorPuente(str(exc)) from exc
        vista.setCurrentBrushPreset(presets[nombre])
    if params.get("tamano") is not None:
        vista.setBrushSize(float(params["tamano"]))
    if params.get("opacidad") is not None:
        vista.setPaintingOpacity(float(params["opacidad"]))
    if params.get("color"):
        vista.setForeGroundColor(ManagedColor.fromQColor(_qcolor(params["color"]), vista.canvas()))
    if "borrador" in params:
        vista.setEraserMode(bool(params["borrador"]))


def _puntos(puntos, minimo=2):
    if not isinstance(puntos, list) or not minimo <= len(puntos) <= 20000:
        raise ErrorPuente("«puntos» tiene que ser una lista de %d a 20000 coordenadas." % minimo)
    salida = []
    for indice, punto in enumerate(puntos, start=1):
        if not isinstance(punto, (list, tuple)) or len(punto) < 2:
            raise ErrorPuente("El punto %d tiene que ser [x, y] o [x, y, presión]." % indice)
        try:
            x, y = float(punto[0]), float(punto[1])
            presion = 1.0 if len(punto) < 3 or punto[2] is None else float(punto[2])
        except (TypeError, ValueError) as exc:
            raise ErrorPuente("El punto %d no es numérico." % indice) from exc
        if not all(math.isfinite(valor) for valor in (x, y, presion)):
            raise ErrorPuente("El punto %d no es finito." % indice)
        salida.append((x, y, max(0.0, min(1.0, presion))))
    return salida


def _leer_imagen(nodo, x, y, w, h):
    crudo = bytes(nodo.pixelData(x, y, w, h))
    return QImage(crudo, w, h, w * 4, _ARGB).copy()


def _escribir_imagen(nodo, imagen, x, y):
    imagen = imagen.convertToFormat(_ARGB)
    datos = imagen.constBits()
    try:
        crudo = datos.asstring(imagen.sizeInBytes())
    except AttributeError:
        crudo = bytes(imagen.bits().asstring(imagen.sizeInBytes()))
    nodo.setPixelData(QByteArray(crudo), x, y, imagen.width(), imagen.height())


def _svg_seguro(svg):
    if not isinstance(svg, str) or not svg.strip():
        raise ErrorPuente("Hace falta el marcado SVG.")
    if len(svg) > 2 * 1024 * 1024:
        raise ErrorPuente("El SVG supera 2 MB.")
    if _SVG_PELIGRO.search(svg) or "@import" in svg:
        raise ErrorPuente("El SVG no puede incluir DOCTYPE, ENTITY, scripts ni importaciones.")
    if re.search(r"<\s*image\b", svg, re.I) or "data:image" in svg.lower():
        raise ErrorPuente("El SVG no puede incrustar imágenes.")
    if _HREF_EXTERNO.search(svg):
        raise ErrorPuente("El SVG no puede enlazar recursos externos.")
    return svg


def _envolver_svg(doc, svg):
    return ajustar_svg_a_lienzo(svg, doc.width(), doc.height(), doc.xRes())


def _capa_vector(doc, ref, crear_nombre=None):
    if ref:
        nodo = _encontrar(doc, ref)
        if nodo.type() != "vectorlayer":
            raise ErrorPuente("La capa %r no es vectorial." % nodo.name())
        return nodo
    activa = doc.activeNode()
    if activa is not None and activa.type() == "vectorlayer":
        return activa
    if not crear_nombre:
        raise ErrorPuente("Indica la capa vectorial.")
    nodo = _nuevo_nodo(doc, "vectorlayer", str(crear_nombre)[:120], {})
    if nodo is None:
        raise ErrorPuente("Krita no pudo crear la capa vectorial.")
    doc.rootNode().addChildNode(nodo, None)
    return nodo


def _forma_svg(doc, forma):
    caja = forma.boundingBox()
    return {"nombre": forma.name(), "tipo": forma.type(), "visible": bool(forma.visible()), "svg": forma.toSvg(),
            "caja": [caja.x(), caja.y(), caja.width(), caja.height()]}


def _reordenar(doc, nodo, params):
    padre = _encontrar(doc, params["padre"]) if params.get("padre") else nodo.parentNode()
    if padre != doc.rootNode() and padre.type() != "grouplayer":
        raise ErrorPuente("El padre tiene que ser un grupo.")
    destino = params.get("destino") or "arriba"
    hermanos = [hijo for hijo in padre.childNodes() if hijo != nodo]
    if destino == "arriba":
        encima = hermanos[-1] if hermanos else None
    elif destino == "abajo":
        encima = None
    elif destino in ("subir", "bajar"):
        if nodo.parentNode() != padre:
            raise ErrorPuente("Subir y bajar se hacen dentro del mismo grupo.")
        indice = padre.childNodes().index(nodo) + (1 if destino == "subir" else -1)
        indice = max(0, min(len(hermanos), indice))
        encima = hermanos[indice - 1] if indice > 0 else None
    else:
        raise ErrorPuente("destino debe ser arriba, abajo, subir o bajar.")
    nodo.remove()
    if encima is None and hermanos:
        padre.addChildNode(nodo, hermanos[0])
        hermanos[0].remove()
        padre.addChildNode(hermanos[0], nodo)
    else:
        padre.addChildNode(nodo, encima)


def _colocar_debajo(nodo, ancla):
    if nodo == ancla:
        raise ErrorPuente("Una capa no puede quedar debajo de sí misma.")
    padre = ancla.parentNode()
    nodo.remove()
    hijos = list(padre.childNodes())
    if ancla not in hijos:
        raise ErrorPuente("No se pudo colocar la capa debajo de %s." % ancla.name())
    indice = hijos.index(ancla)
    if indice > 0:
        padre.addChildNode(nodo, hijos[indice - 1])
    else:
        padre.addChildNode(nodo, ancla)
        ancla.remove()
        padre.addChildNode(ancla, nodo)


def _poner_debajo(doc, nuevo, nodo):
    padre = nodo.parentNode()
    hijos = padre.childNodes()
    indice = hijos.index(nodo)
    if indice > 0:
        padre.addChildNode(nuevo, hijos[indice - 1])
    else:
        padre.addChildNode(nuevo, nodo)
        nodo.remove()
        padre.addChildNode(nodo, nuevo)


def _capturar(doc, params, origen):
    ancho, alto = doc.width(), doc.height()
    x = _entero(params, "x", 0, 0, max(0, ancho - 1))
    y = _entero(params, "y", 0, 0, max(0, alto - 1))
    w = min(_entero(params, "ancho", ancho - x, 1), ancho - x)
    h = min(_entero(params, "alto", alto - y, 1), alto - y)
    capa = None
    if origen == "capa" or params.get("capa"):
        nodo = _encontrar(doc, params.get("capa") or "activa")
        capa = nodo.name()
        if hasattr(nodo, "projectionPixelData"):
            imagen = QImage(bytes(nodo.projectionPixelData(x, y, w, h)), w, h, w * 4, _ARGB).copy()
        else:
            imagen = nodo.thumbnail(w, h)
    else:
        imagen = doc.projection(x, y, w, h)
    if imagen is None or imagen.isNull():
        raise ErrorPuente("Krita no devolvió la captura.")
    imagen = _escalar(imagen, _entero(params, "tamano_maximo", 1280, 64, 2048))
    png, pw, ph = _png_base64(imagen)
    return {
        "png_base64": png,
        "ancho": pw,
        "alto": ph,
        "origen": origen,
        "capa": capa,
        "region": [x, y, w, h],
        "lienzo": {"ancho": ancho, "alto": alto},
    }


def _segmentos(params, comando, nombre):
    doc = _documento()
    puntos = _puntos(params.get("puntos"), minimo=2)

    def accion():
        nodo = _capa_pintable(doc, params.get("capa") or params.get("nombre_capa"), crear=True, nombre=nombre)
        vista = _vista(doc)
        guardado = _guardar_pincel(vista)
        preview = _apagar_vista_instantanea()
        try:
            _poner_pincel(vista, params)
            esperar_lienzo_libre(doc)
            for inicio, fin in zip(puntos, puntos[1:]):
                nodo.paintLine(
                    QPoint(round(inicio[0]), round(inicio[1])),
                    QPoint(round(fin[0]), round(fin[1])),
                    inicio[2],
                    fin[2],
                    "ForegroundColor",
                )
            esperar_lienzo_libre(doc)
        finally:
            _restaurar_pincel(vista, guardado)
            if preview is not None:
                preview.setChecked(True)
        return {"capa": nodo.name(), "trazos": len(puntos) - 1, "motor": "paintLine"}

    # Un paintLine por tramo. No deshacer más de los que esta llamada creó.
    return _con_historial(doc, comando, accion, pasos_emitidos=len(puntos) - 1)


def _ruta_kra(ruta):
    if not isinstance(ruta, str) or not ruta.strip() or "\x00" in ruta:
        raise ErrorPuente("Ruta inválida.")
    if not ruta.lower().endswith(".kra"):
        raise ErrorPuente("La ruta tiene que terminar en .kra.")
    return ruta


def _guardar(doc, params):
    doc.setBatchmode(True)
    esperar_lienzo_libre(doc)
    if params.get("ruta"):
        ruta = _ruta_kra(params["ruta"])
        ok = doc.saveAs(ruta)
    else:
        if not doc.fileName():
            raise ErrorPuente("El documento no tiene ruta. Pasa «ruta» terminada en .kra.")
        ok = doc.save()
        ruta = doc.fileName()
    if not ok:
        raise ErrorPuente("Krita no pudo guardar el documento.")
    return {"ruta": str(ruta), "archivo": doc.fileName() or str(ruta)}


# ---------------------------------------------------------------- documentos
def documento_crear(params):
    ancho = _entero(params, "ancho", 1920, 1, 16384)
    alto = _entero(params, "alto", 1080, 1, 16384)
    nombre = str(params.get("nombre") or "Sin título")[:120]
    resolucion = float(params.get("resolucion_ppp") or 300)
    app = Krita.instance()
    doc = app.createDocument(ancho, alto, nombre, "RGBA", "U8", "sRGB-elle-V2-srgbtrc.icc", resolucion)
    if doc is None:
        doc = app.createDocument(ancho, alto, nombre, "RGBA", "U8", "", resolucion)
    if doc is None:
        raise ErrorPuente("Krita no pudo crear el documento.")
    ventana = app.activeWindow()
    if ventana is not None:
        ventana.addView(doc)
    app.setActiveDocument(doc)
    if not doc.rootNode().childNodes():
        doc.rootNode().addChildNode(doc.createNode("Fondo", "paintlayer"), None)
    return _doc_breve(doc)


def documento_abrir(params):
    ruta = _ruta_kra(params.get("ruta") or "")
    app = Krita.instance()
    doc = app.openDocument(ruta)
    if doc is None:
        raise ErrorPuente("Krita no pudo abrir %s." % ruta)
    ventana = app.activeWindow()
    if ventana is not None:
        ventana.addView(doc)
    app.setActiveDocument(doc)
    return _doc_breve(doc)


def documento_guardar(params):
    doc = _documento()
    return _con_historial(doc, "documento.guardar", lambda: _guardar(doc, params))


def documento_cerrar(params):
    doc = _documento()

    def accion():
        guardado = _guardar(doc, params)["ruta"] if params.get("guardar") else None
        doc.setModified(False)
        doc.setBatchmode(True)
        doc.close()
        return {"guardado": guardado}

    return _con_historial(doc, "documento.cerrar", accion)


def documento_propiedades(_params):
    doc = _documento()
    info = _doc_breve(doc)
    info.update(
        {
            "modelo_color": doc.colorModel(),
            "profundidad": doc.colorDepth(),
            "modificado": bool(doc.modified()),
            "capas": _arbol(doc),
        }
    )
    info.update(datos_tiempo(doc))
    return info


def documento_redimensionar(params):
    doc = _documento()

    def accion():
        doc.resizeImage(
            _entero(params, "x", 0),
            _entero(params, "y", 0),
            _entero(params, "ancho", None, 1, 16384),
            _entero(params, "alto", None, 1, 16384),
        )
        _refrescar(doc)
        return _doc_breve(doc)

    return _con_historial(doc, "documento.redimensionar", accion)


def documento_guias(params):
    doc = _documento()

    def accion():
        if params.get("limpiar"):
            doc.setHorizontalGuides([])
            doc.setVerticalGuides([])
        for clave, asignar in (("horizontal", doc.setHorizontalGuides), ("vertical", doc.setVerticalGuides)):
            if params.get(clave) is not None:
                valores = params[clave]
                if not isinstance(valores, list) or not all(isinstance(valor, (int, float)) for valor in valores):
                    raise ErrorPuente("%s tiene que ser una lista de posiciones en píxeles." % clave)
                asignar([float(valor) for valor in valores])
        if params.get("visible") is not None:
            doc.setGuidesVisible(bool(params["visible"]))
        return {
            "horizontal": list(doc.horizontalGuides()),
            "vertical": list(doc.verticalGuides()),
            "visible": bool(doc.guidesVisible()),
        }

    return _con_historial(doc, "documento.guias", accion)


# ----------------------------------------------------------------- capturas
def captura_lienzo(params):
    doc = _documento()
    esperar_lienzo_libre(doc)
    return _capturar(doc, params, "documento")


def captura_capa(params):
    doc = _documento()
    esperar_lienzo_libre(doc)
    params = dict(params)
    params.setdefault("capa", "activa")
    return _capturar(doc, params, "capa")


def captura_region(params):
    doc = _documento()
    esperar_lienzo_libre(doc)
    return _capturar(doc, params, "region")


def captura_fotograma(params):
    doc = _documento()
    fotograma = _entero(params, "fotograma", None, 0, 100000)
    previo = doc.currentTime()
    try:
        doc.setCurrentTime(fotograma)
        esperar_lienzo_libre(doc)
        captura = _capturar(doc, params, "fotograma")
        captura["fotograma"] = fotograma
        return captura
    finally:
        doc.setCurrentTime(previo)
        esperar_lienzo_libre(doc)


# -------------------------------------------------------------------- capas
def _crear_tipo(tipo, params, mascara=False, comando="capa.crear"):
    doc = _documento()
    return _con_historial(doc, comando, lambda: _crear(doc, tipo, params, mascara))


def capa_crear_raster(params):
    return _crear_tipo("paintlayer", params, comando="capa.crear_raster")


def capa_crear_vector(params):
    return _crear_tipo("vectorlayer", params, comando="capa.crear_vector")


def capa_crear_grupo(params):
    return _crear_tipo("grouplayer", params, comando="capa.crear_grupo")


def capa_crear_filtro(params):
    return _crear_tipo("filterlayer", params, comando="capa.crear_filtro")


def capa_crear_mascara(params):
    tipo = "transparencymask" if params.get("tipo") == "transparencia" else "filtermask"
    return _crear_tipo(tipo, params, mascara=True, comando="capa.crear_mascara")


def capa_listar(_params):
    doc = _documento()
    activa = doc.activeNode()
    return {"activa": None if activa is None else _uid(activa), "capas": _arbol(doc)}


def capa_seleccionar(params):
    doc = _documento()
    nodo = _encontrar(doc, params.get("capa"))
    doc.setActiveNode(nodo)
    return _info(nodo, False)


def _ajustar(comando, params, aplicar):
    doc = _documento()

    def accion():
        nodo = _encontrar(doc, params.get("capa"))
        aplicar(doc, nodo)
        _refrescar(doc)
        return _info(nodo, False)

    return _con_historial(doc, comando, accion)


def capa_renombrar(params):
    nombre = str(params.get("nombre") or "").strip()
    if not nombre:
        raise ErrorPuente("Falta el nombre nuevo.")
    return _ajustar("capa.renombrar", params, lambda _doc, nodo: nodo.setName(nombre[:120]))


def capa_opacidad(params):
    valor = params.get("opacidad")
    try:
        numero = float(valor)
    except (TypeError, ValueError) as exc:
        raise ErrorPuente("La opacidad tiene que ser un número entre 0 y 1.") from exc
    if not 0 <= numero <= 1:
        raise ErrorPuente("La opacidad tiene que estar entre 0 y 1.")
    return _ajustar("capa.opacidad", params, lambda _doc, nodo: nodo.setOpacity(int(round(numero * 255))))


def capa_modo_fusion(params):
    modo = str(params.get("modo") or "").strip()
    heredar = params.get("heredar_alfa")
    if heredar is not None and not isinstance(heredar, bool):
        heredar = str(heredar).strip().lower() in {"1", "true", "si", "sí", "yes"}
    if not modo and heredar is None:
        raise ErrorPuente("Falta el modo de fusión.")

    def aplicar(_doc, nodo):
        if modo:
            nodo.setBlendingMode(modo)
        if heredar is not None and hasattr(nodo, "setInheritAlpha"):
            nodo.setInheritAlpha(bool(heredar))

    return _ajustar("capa.modo_fusion", params, aplicar)


def capa_visibilidad(params):
    return _ajustar("capa.visibilidad", params, lambda _doc, nodo: nodo.setVisible(bool(params.get("visible", True))))


def capa_bloqueo(params):
    return _ajustar("capa.bloqueo", params, lambda _doc, nodo: nodo.setLocked(bool(params.get("bloqueada", True))))


def capa_mover(params):
    doc = _documento()

    def accion():
        nodo = _encontrar(doc, params.get("capa"))
        if nodo.locked():
            raise ErrorPuente("La capa está bloqueada.")
        if params.get("debajo_de"):
            _colocar_debajo(nodo, _encontrar(doc, params["debajo_de"]))
        if any(params.get(clave) is not None for clave in ("x", "y", "dx", "dy")):
            posicion = nodo.position()
            x = int(params["x"]) if params.get("x") is not None else posicion.x()
            y = int(params["y"]) if params.get("y") is not None else posicion.y()
            nodo.move(x + int(params.get("dx") or 0), y + int(params.get("dy") or 0))
        if any(params.get(clave) for clave in ("destino", "padre")) and not params.get("debajo_de"):
            _reordenar(doc, nodo, params)
        _refrescar(doc)
        return _info(nodo, False)

    return _con_historial(doc, "capa.mover", accion)


def capa_duplicar(params):
    doc = _documento()

    def accion():
        nodo = _encontrar(doc, params.get("capa"))
        copia = nodo.duplicate()
        if params.get("nombre"):
            copia.setName(str(params["nombre"])[:120])
        nodo.parentNode().addChildNode(copia, nodo)
        doc.setActiveNode(copia)
        _refrescar(doc)
        return _info(copia, False)

    return _con_historial(doc, "capa.duplicar", accion)


def capa_combinar(params):
    doc = _documento()

    def accion():
        nodo = _encontrar(doc, params.get("capa"))
        hijos = nodo.parentNode().childNodes()
        if hijos.index(nodo) == 0:
            raise ErrorPuente("La capa %r no tiene otra debajo para combinarse." % nodo.name())
        esperar_lienzo_libre(doc)
        combinada = nodo.mergeDown()
        _refrescar(doc)
        if combinada is None:
            combinada = doc.activeNode()
        return _info(combinada, False)

    return _con_historial(doc, "capa.combinar", accion)


def capa_borrar(params):
    doc = _documento()

    def accion():
        nodo = _encontrar(doc, params.get("capa"))
        nombre = nodo.name()
        nodo.remove()
        _refrescar(doc)
        return {"borrada": nombre}

    return _con_historial(doc, "capa.borrar", accion)


def capa_transformar(params):
    doc = _documento()

    def accion():
        nodo = _encontrar(doc, params.get("capa"))
        if nodo.locked():
            raise ErrorPuente("La capa está bloqueada.")
        if params.get("escala_x") is not None or params.get("escala_y") is not None:
            caja = nodo.bounds()
            sx = float(params.get("escala_x") or 1)
            sy = float(params.get("escala_y") or 1)
            nodo.scaleNode(
                QPointF(caja.x() + caja.width() / 2.0, caja.y() + caja.height() / 2.0),
                max(1, int(caja.width() * sx)),
                max(1, int(caja.height() * sy)),
                "Bicubic",
            )
        if params.get("grados"):
            nodo.rotateNode(math.radians(float(params["grados"])))
        _refrescar(doc)
        return _info(nodo, False)

    return _con_historial(doc, "capa.transformar", accion)


def capa_referencia(params):
    doc = _documento()
    estado = preparar(params.get("nombre") or params.get("capa") or "referencia")

    def accion():
        if params.get("capa"):
            nodo = _encontrar(doc, params["capa"])
            nodo.setName(nombre_referencia(nodo.name() if nodo.name().lower().startswith("referencia:") else estado["nombre"]))
        else:
            nodo = doc.createNode(estado["nombre"][:120], "paintlayer")
            if nodo is None:
                raise ErrorPuente("Krita no pudo crear la capa de referencia.")
            doc.rootNode().addChildNode(nodo, None)
        nodo.setLocked(True)
        nodo.setVisible(False)
        if hasattr(nodo, "setColorLabel"):
            nodo.setColorLabel(1)
        doc.setActiveNode(nodo)
        _refrescar(doc)
        return _info(nodo, False)

    return _con_historial(doc, "capa.referencia", accion)


# ----------------------------------------------------------------- pinceles
def pincel_listar(params):
    nombres = sorted(Krita.instance().resources("preset"))
    filtro = str(params.get("filtro") or "").strip().lower()
    if filtro:
        nombres = [nombre for nombre in nombres if filtro in nombre.lower()]
    return {"count": len(nombres), "presets": nombres}


def _vista_doc():
    return _vista(_documento()), _documento()


def pincel_seleccionar(params):
    if not params.get("preset"):
        raise ErrorPuente("Falta el nombre exacto del preset.")
    vista, doc = _vista_doc()

    def accion():
        _poner_pincel(vista, params)
        return {"preset": params["preset"]}

    return _con_historial(doc, "pincel.seleccionar", accion)


def pincel_tamano(params):
    vista, doc = _vista_doc()
    tamano = float(params.get("tamano"))

    def accion():
        vista.setBrushSize(tamano)
        return {"tamano": tamano}

    return _con_historial(doc, "pincel.tamano", accion)


def pincel_opacidad(params):
    vista, doc = _vista_doc()
    opacidad = float(params.get("opacidad"))

    def accion():
        vista.setPaintingOpacity(opacidad)
        return {"opacidad": opacidad}

    return _con_historial(doc, "pincel.opacidad", accion)


def pincel_color_frente(params):
    vista, doc = _vista_doc()
    color = _qcolor(params.get("color"))

    def accion():
        vista.setForeGroundColor(ManagedColor.fromQColor(color, vista.canvas()))
        return {"color": params.get("color"), "destino": "frente"}

    return _con_historial(doc, "pincel.color_frente", accion)


def pincel_color_fondo(params):
    vista, doc = _vista_doc()
    color = _qcolor(params.get("color"))
    if not hasattr(vista, "setBackGroundColor"):
        raise ErrorPuente("Esta versión de Krita no deja cambiar el color de fondo desde el script.")

    def accion():
        vista.setBackGroundColor(ManagedColor.fromQColor(color, vista.canvas()))
        return {"color": params.get("color"), "destino": "fondo"}

    return _con_historial(doc, "pincel.color_fondo", accion)


def trazo_linea(params):
    return _segmentos(params, "trazo.linea", "Tinta")


def trazo_tinta(params):
    """Entintado asistido: paintLine con presión, un deshacer para todo el trazo."""
    return _segmentos(params, "trazo.tinta", "Tinta")


# ------------------------------------------------------------- formas y selección
def _dibujar_forma(pintor, forma):
    tipo = forma.get("tipo")
    color = _qcolor(forma.get("color") or "#000000")
    grosor = float(forma.get("grosor") or 2)
    if tipo == "linea":
        pintor.setPen(QPen(color, grosor))
        pintor.drawLine(QPointF(float(forma["x1"]), float(forma["y1"])), QPointF(float(forma["x2"]), float(forma["y2"])))
    elif tipo == "rect":
        pintor.setPen(QPen(color, grosor))
        pintor.drawRect(QRectF(float(forma["x"]), float(forma["y"]), float(forma["ancho"]), float(forma["alto"])))
    elif tipo == "elipse":
        pintor.setPen(QPen(color, grosor))
        pintor.drawEllipse(QPointF(float(forma["cx"]), float(forma["cy"])), float(forma["rx"]), float(forma["ry"]))
    else:
        raise ErrorPuente("Tipo de forma desconocido: %s. Usa linea, rect o elipse." % tipo)


def forma_dibujar(params):
    doc = _documento()
    formas = params.get("formas")
    if isinstance(formas, str):
        try:
            formas = json.loads(formas)
        except ValueError as exc:
            raise ErrorPuente("«formas» no es JSON.") from exc
    if not isinstance(formas, list) or not formas:
        raise ErrorPuente("«formas» tiene que ser una lista.")

    def accion():
        nodo = _capa_pintable(doc, params.get("capa"), crear=True, nombre=str(params.get("nombre") or "Formas"))
        imagen = _leer_imagen(nodo, 0, 0, doc.width(), doc.height())
        pintor = QPainter(imagen)
        try:
            pintor.setRenderHint(_enum(QPainter, "RenderHint", "Antialiasing"), True)
            for forma in formas:
                _dibujar_forma(pintor, forma)
        finally:
            pintor.end()
        _escribir_imagen(nodo, imagen, 0, 0)
        _refrescar(doc)
        return {"dibujadas": len(formas), "capa": nodo.name()}

    return _con_historial(doc, "forma.dibujar", accion)


def forma_rellenar(params):
    doc = _documento()

    def accion():
        nodo = _capa_pintable(doc, params.get("capa"), crear=True, nombre=str(params.get("nombre") or "Relleno"))
        seleccion = doc.selection()
        if params.get("ancho") and params.get("alto"):
            x, y = int(params.get("x") or 0), int(params.get("y") or 0)
            w, h = int(params["ancho"]), int(params["alto"])
        elif seleccion is not None and seleccion.width() > 0:
            x, y, w, h = seleccion.x(), seleccion.y(), seleccion.width(), seleccion.height()
        else:
            raise ErrorPuente("El relleno necesita una selección o ancho y alto.")
        imagen = _leer_imagen(nodo, x, y, w, h)
        pintor = QPainter(imagen)
        try:
            if params.get("color"):
                pintor.fillRect(0, 0, w, h, _qcolor(params["color"]))
                if seleccion is not None and not params.get("ancho"):
                    mascara = QImage(bytes(seleccion.pixelData(x, y, w, h)), w, h, w, _ALPHA8).copy()
                    pintor.setCompositionMode(_enum(QPainter, "CompositionMode", "CompositionMode_DestinationIn"))
                    pintor.drawImage(0, 0, mascara)
            else:
                pintor.setCompositionMode(_enum(QPainter, "CompositionMode", "CompositionMode_Clear"))
                pintor.fillRect(0, 0, w, h, QColor(0, 0, 0, 0))
        finally:
            pintor.end()
        _escribir_imagen(nodo, imagen, x, y)
        _refrescar(doc)
        return {"relleno": [x, y, w, h], "capa": nodo.name()}

    return _con_historial(doc, "forma.rellenar", accion)


def _aplicar_fusion(nodo, params):
    modo = params.get("modo_fusion") or params.get("modo")
    if modo:
        nodo.setBlendingMode(str(modo))
    if "heredar_alfa" in params and params.get("heredar_alfa") is not None and hasattr(nodo, "setInheritAlpha"):
        nodo.setInheritAlpha(bool(params["heredar_alfa"]))


def _pintar_poligono(doc, nodo, puntos, params):
    imagen = _leer_imagen(nodo, 0, 0, doc.width(), doc.height())
    pintor = QPainter(imagen)
    try:
        pintor.setRenderHint(_enum(QPainter, "RenderHint", "Antialiasing"), True)
        trazo = QPainterPath()
        trazo.moveTo(QPointF(puntos[0][0], puntos[0][1]))
        for x, y, _presion in puntos[1:]:
            trazo.lineTo(QPointF(x, y))
        trazo.closeSubpath()
        color = _qcolor(params.get("color") or "#000000")
        if params.get("opacidad") is not None:
            color.setAlphaF(max(0.0, min(1.0, float(params["opacidad"]))))
        pintor.setBrush(color)
        grosor = params.get("grosor") if params.get("grosor") is not None else params.get("tamano")
        if grosor:
            pintor.setPen(QPen(_qcolor(params.get("color_contorno") or params.get("color") or "#000000"), float(grosor)))
        else:
            pintor.setPen(_enum(_qt(), "PenStyle", "NoPen"))
        pintor.drawPath(trazo)
    finally:
        pintor.end()
    _escribir_imagen(nodo, imagen, 0, 0)


def forma_poligono(params):
    """Silueta cerrada rellena. Un solo paso de historial, sin fugas de selección."""
    doc = _documento()
    puntos = _puntos(params.get("puntos"), minimo=3)

    def accion():
        nodo = _capa_pintable(doc, params.get("capa"), crear=True, nombre=str(params.get("nombre") or "Forma"))
        _aplicar_fusion(nodo, params)
        _pintar_poligono(doc, nodo, puntos, params)
        _refrescar(doc)
        return {"capa": nodo.name(), "puntos": len(puntos), "motor": "poligono"}

    return _con_historial(doc, "forma.poligono", accion, pasos_emitidos=1)


def _pintar_un_trazo(doc, item):
    tipo = str(item.get("tipo") or item.get("trazo") or "linea").strip().lower()
    nodo = _capa_pintable(
        doc,
        item.get("capa") or item.get("nombre_capa"),
        crear=True,
        nombre=str(item.get("nombre") or item.get("capa") or "Trazo"),
    )
    _aplicar_fusion(nodo, item)
    if tipo in {"poligono", "relleno_forma", "fill", "silueta"}:
        puntos = _puntos(item.get("puntos"), minimo=3)
        _pintar_poligono(doc, nodo, puntos, item)
        return 1
    puntos = _puntos(item.get("puntos"), minimo=2)
    vista = _vista(doc)
    guardado = _guardar_pincel(vista)
    preview = _apagar_vista_instantanea()
    try:
        _poner_pincel(vista, item)
        esperar_lienzo_libre(doc)
        for inicio, fin in zip(puntos, puntos[1:]):
            nodo.paintLine(
                QPoint(round(inicio[0]), round(inicio[1])),
                QPoint(round(fin[0]), round(fin[1])),
                inicio[2],
                fin[2],
                "ForegroundColor",
            )
        esperar_lienzo_libre(doc)
    finally:
        _restaurar_pincel(vista, guardado)
        if preview is not None:
            preview.setChecked(True)
    return len(puntos) - 1


def trazo_lote(params):
    """Varios trazos o siluetas en una sola llamada y un solo respaldo."""
    doc = _documento()
    trazos = params.get("trazos")
    if isinstance(trazos, str):
        try:
            trazos = json.loads(trazos)
        except ValueError as exc:
            raise ErrorPuente("«trazos» no es JSON.") from exc
    if not isinstance(trazos, list) or not trazos:
        raise ErrorPuente("«trazos» tiene que ser una lista.")
    pasos = 0
    for item in trazos:
        if not isinstance(item, dict):
            raise ErrorPuente("Cada trazo del lote tiene que ser un objeto.")
        tipo = str(item.get("tipo") or item.get("trazo") or "linea").strip().lower()
        cantidad = len(item.get("puntos") or [])
        pasos += 1 if tipo in {"poligono", "relleno_forma", "fill", "silueta"} else max(0, cantidad - 1)

    def accion():
        pasos = 0
        capas = []
        for item in trazos:
            if not isinstance(item, dict):
                raise ErrorPuente("Cada trazo del lote tiene que ser un objeto.")
            pasos += _pintar_un_trazo(doc, item)
            capas.append(item.get("capa") or item.get("nombre") or "Trazo")
        _refrescar(doc)
        return {"trazos": len(trazos), "capas": capas, "motor": "lote", "pasos_emitidos": pasos}

    return _con_historial(doc, "trazo.lote", accion, pasos_emitidos=pasos)


def seleccion_definir(params):
    doc = _documento()
    tipo = params.get("tipo") or "rect"

    def accion():
        if tipo == "ninguna":
            doc.setSelection(None)
            return {"seleccion": None}
        seleccion = Selection()
        if tipo == "todo":
            seleccion.select(0, 0, doc.width(), doc.height(), 255)
        elif tipo == "rect":
            seleccion.select(
                _entero(params, "x"),
                _entero(params, "y"),
                _entero(params, "ancho", None, 1),
                _entero(params, "alto", None, 1),
                255,
            )
        elif tipo == "elipse":
            mascara = QImage(doc.width(), doc.height(), _ALPHA8)
            mascara.fill(_enum(_qt(), "GlobalColor", "transparent"))
            pintor = QPainter(mascara)
            try:
                pintor.setPen(_enum(_qt(), "PenStyle", "NoPen"))
                pintor.setBrush(QColor(0, 0, 0, 255))
                pintor.drawEllipse(
                    QRectF(
                        float(params["x"]),
                        float(params["y"]),
                        float(params["ancho"]),
                        float(params["alto"]),
                    )
                )
            finally:
                pintor.end()
            seleccion = Selection()
            bits = mascara.constBits()
            try:
                datos = bits.asstring(mascara.sizeInBytes())
            except AttributeError:
                datos = bytes(bits)
            seleccion.setPixelData(QByteArray(datos), 0, 0, doc.width(), doc.height())
        else:
            raise ErrorPuente("tipo debe ser rect, elipse, todo o ninguna.")
        doc.setSelection(seleccion)
        return {"seleccion": [seleccion.x(), seleccion.y(), seleccion.width(), seleccion.height()]}

    return _con_historial(doc, "seleccion.definir", accion)


def seleccion_modificar(params):
    doc = _documento()
    operacion = params.get("operacion")

    def accion():
        seleccion = doc.selection()
        if seleccion is None:
            raise ErrorPuente("No hay una selección.")
        cantidad = _entero(params, "cantidad", 1, 0, 500)
        if operacion == "invertir":
            seleccion.invert()
        elif operacion == "crecer":
            seleccion.grow(cantidad, cantidad)
        elif operacion == "encoger":
            seleccion.shrink(cantidad, cantidad, False)
        elif operacion == "suavizar":
            seleccion.feather(cantidad)
        else:
            raise ErrorPuente("operacion debe ser invertir, crecer, encoger o suavizar.")
        doc.setSelection(seleccion)
        return {"seleccion": [seleccion.x(), seleccion.y(), seleccion.width(), seleccion.height()]}

    return _con_historial(doc, "seleccion.modificar", accion)


def filtro_aplicar(params):
    doc = _documento()
    if not params.get("nombre"):
        raise ErrorPuente("Falta el nombre del filtro.")

    def accion():
        nodo = _capa_pintable(doc, params.get("capa"), crear=False)
        filtro = _filtro_krita(params["nombre"], params.get("parametros"))
        preview = _apagar_vista_instantanea()
        try:
            esperar_lienzo_libre(doc)
            filtro.apply(nodo, 0, 0, doc.width(), doc.height())
            esperar_lienzo_libre(doc)
        finally:
            if preview is not None:
                preview.setChecked(True)
        return _info(nodo, False)

    return _con_historial(doc, "filtro.aplicar", accion)


# -------------------------------------------------------------------- extras
def vector_anadir(params):
    doc = _documento()
    svg = _svg_seguro(params.get("svg") or "")

    def accion():
        capa = _capa_vector(doc, params.get("capa"), params.get("nombre") or "Vector")
        formas = capa.addShapesFromSvg(_envolver_svg(doc, svg))
        if not formas:
            raise ErrorPuente("Krita no creó formas con ese SVG.")
        doc.setActiveNode(capa)
        _refrescar(doc)
        return {"capa": capa.name(), "formas": [_forma_svg(doc, forma) for forma in formas]}

    return _con_historial(doc, "vector.anadir", accion)


def vector_leer(params):
    doc = _documento()
    capa = _capa_vector(doc, params.get("capa"))
    return {"capa": capa.name(), "svg": capa.toSvg(), "formas": [_forma_svg(doc, forma) for forma in capa.shapes()]}


def vector_modificar(params):
    doc = _documento()
    svg = _svg_seguro(params.get("svg") or "")

    def accion():
        capa = _capa_vector(doc, params.get("capa"))
        nombres = params.get("nombres")
        if nombres in ("todas", ["todas"], None):
            victimas = list(capa.shapes())
        else:
            if not isinstance(nombres, list):
                raise ErrorPuente("«nombres» tiene que ser una lista o «todas».")
            victimas = [forma for forma in capa.shapes() if forma.name() in nombres]
        for forma in victimas:
            forma.remove()
        nuevas = capa.addShapesFromSvg(_envolver_svg(doc, svg))
        if not nuevas:
            raise ErrorPuente("Krita no creó formas con el SVG nuevo.")
        _refrescar(doc)
        return {"capa": capa.name(), "reemplazadas": len(victimas), "formas": [_forma_svg(doc, forma) for forma in nuevas]}

    return _con_historial(doc, "vector.modificar", accion)


def paleta_colores(params):
    from krita import Palette

    nombre = str(params.get("nombre") or "")
    recurso = Krita.instance().resources("palette").get(nombre)
    if recurso is None:
        raise ErrorPuente("No hay una paleta llamada %r." % nombre)
    paleta = Palette(recurso)
    colores = []
    for indice in range(paleta.colorsCountTotal()):
        muestra = paleta.colorSetEntryByIndex(indice)
        if muestra is None or not muestra.isValid():
            continue
        color = muestra.color()
        componentes = color.componentsOrdered()
        hex_color = None
        if componentes and color.colorModel() in ("RGBA", "GRAYA"):
            canales = componentes[:3] if color.colorModel() == "RGBA" else componentes[:1] * 3
            hex_color = "#%02x%02x%02x" % tuple(max(0, min(255, int(round(canal * 255)))) for canal in canales)
        colores.append({"nombre": muestra.name(), "hex": hex_color})
    return {"nombre": nombre, "colores": colores}


def accion_listar(params):
    app = Krita.instance()
    if params.get("nombre"):
        doc = app.activeDocument()
        accion = app.action(str(params["nombre"]))
        if accion is None:
            raise ErrorPuente("Krita no tiene la acción %r." % params["nombre"])

        def correr():
            if hasattr(accion, "isEnabled") and not accion.isEnabled():
                raise ErrorPuente("La acción %r no está disponible ahora." % params["nombre"])
            accion.trigger()
            if doc is not None:
                esperar_lienzo_libre(doc)
            return {"ejecutada": params["nombre"]}

        if doc is None:
            return correr()
        return _con_historial(doc, "accion.listar", correr)
    filtro = str(params.get("filtro") or "").lower()
    limite = _entero(params, "limite", 200, 1, 5000)
    salida = []
    for accion in app.actions():
        nombre = accion.objectName()
        texto = accion.text().replace("&", "")
        if nombre and (not filtro or filtro in nombre.lower() or filtro in texto.lower()):
            salida.append({"nombre": nombre, "texto": texto})
    salida.sort(key=lambda item: item["nombre"])
    return {"acciones": salida[:limite]}


def animacion_fps(params):
    doc = _documento()

    def accion():
        doc.setFramesPerSecond(_entero(params, "fps", None, 1, 240))
        return {"fps": doc.framesPerSecond()}

    return _con_historial(doc, "animacion.fps", accion)


def animacion_rango(params):
    doc = _documento()

    def accion():
        inicio = _entero(params, "inicio", doc.fullClipRangeStartTime(), 0, 100000)
        fin = _entero(params, "fin", doc.fullClipRangeEndTime(), inicio, 100000)
        doc.setFullClipRangeStartTime(inicio)
        doc.setFullClipRangeEndTime(fin)
        doc.setPlayBackRange(inicio, fin)
        return {"inicio": inicio, "fin": fin}

    return _con_historial(doc, "animacion.rango", accion)


def animacion_fotograma(params):
    doc = _documento()
    fotograma = _entero(params, "fotograma", None, 0, 100000)
    doc.setCurrentTime(fotograma)
    esperar_lienzo_libre(doc)
    return {"fotograma": doc.currentTime()}


def animacion_clave(params):
    doc = _documento()
    accion_nombre = ACCIONES_CLAVE.get(params.get("accion"))
    if accion_nombre is None:
        raise ErrorPuente("accion debe ser insertar, copiar o borrar.")

    def accion():
        nodo = _encontrar(doc, params.get("capa"))
        if nodo.type() != "paintlayer":
            raise ErrorPuente("Los fotogramas clave van en una capa raster.")
        fotograma = _entero(params, "fotograma", None, 0, 100000)
        _vista(doc)
        if hasattr(nodo, "animated") and not nodo.animated() and hasattr(nodo, "enableAnimation"):
            nodo.enableAnimation()
        doc.setActiveNode(nodo)
        doc.setCurrentTime(fotograma)
        esperar_lienzo_libre(doc)
        comando = Krita.instance().action(accion_nombre)
        if comando is None:
            raise ErrorPuente("Esta versión de Krita no tiene la acción %r." % accion_nombre)
        comando.trigger()
        esperar_lienzo_libre(doc)
        return {"capa": nodo.name(), "fotograma": fotograma, "accion": params.get("accion")}

    return _con_historial(doc, "animacion.clave", accion)


def animacion_cebolla(params):
    doc = _documento()

    def accion():
        comando = Krita.instance().action("toggle_onion_skin")
        if comando is None:
            raise ErrorPuente("Esta versión de Krita no tiene papel cebolla.")
        activo = params.get("activo")
        if activo is None or bool(activo) != bool(comando.isChecked()):
            comando.trigger()
        return {"activo": bool(comando.isChecked())}

    return _con_historial(doc, "animacion.cebolla", accion)


def animacion_cebolla_configurar(params):
    doc = _documento()

    def accion():
        escritos = {}
        aplicacion = Krita.instance()
        for clave, ajuste in CEBOLLA.items():
            if params.get(clave) is not None:
                aplicacion.writeSetting("onionSkin", ajuste, str(params[clave]))
                escritos[clave] = params[clave]
        if not escritos:
            raise ErrorPuente("Indica fotogramas_previos, fotogramas_siguientes u opacidad.")
        return {"configuracion": escritos}

    return _con_historial(doc, "animacion.cebolla_configurar", accion)


# ------------------------------------------------------------------- acabado
def _bytes_capa(nodo, x, y, w, h):
    if hasattr(nodo, "projectionPixelData"):
        return bytes(nodo.projectionPixelData(x, y, w, h))
    return bytes(nodo.pixelData(x, y, w, h))


def _guardar_png(imagen, ruta):
    if not imagen.save(str(ruta), "PNG"):
        raise ErrorPuente("No se pudo escribir %s." % ruta)


def capa_contorno(params):
    doc = _documento()

    def accion():
        nodo = _encontrar(doc, params.get("capa"))
        ancho, alto = doc.width(), doc.height()
        solido = alpha_mask(_bytes_capa(nodo, 0, 0, ancho, alto), int(params.get("umbral") or 128))
        if not solido.strip(b"\x00"):
            raise ErrorPuente("La capa %r no tiene píxeles que contornear." % nodo.name())
        anillo = mask_and_not(dilate(solido, ancho, alto, int(params.get("grosor") or 1), params.get("forma") or "round"), solido)
        color = _hex_a_rgba(params.get("color") or "#000000")
        destino = doc.createNode(str(params.get("nombre") or ("contorno de " + nodo.name()))[:120], "paintlayer")
        if destino is None:
            raise ErrorPuente("Krita no pudo crear la capa del contorno.")
        _poner_debajo(doc, destino, nodo)
        destino.setPixelData(QByteArray(paint_mask(anillo, color)), 0, 0, ancho, alto)
        _refrescar(doc)
        return {"capa": destino.name(), "pixeles": anillo.count(b"\xff")}

    return _con_historial(doc, "capa.contorno", accion)


def capas_exportar(params):
    from pathlib import Path

    doc = _documento()
    validar_exportacion(_arbol(doc))
    carpeta = carpeta_exportacion(params.get("carpeta"), doc.fileName(), "capas")
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ErrorPuente("No pude crear la carpeta de exportación %s: %s" % (carpeta, exc)) from exc
    esperar_lienzo_libre(doc)
    manifiesto = []
    for nodo in _caminar(doc.rootNode()):
        if nodo.type() == "grouplayer" or not nodo.visible():
            continue
        caja = nodo.bounds()
        if caja.width() <= 0 or caja.height() <= 0:
            continue
        x, y = max(0, caja.x()), max(0, caja.y())
        w = min(doc.width(), caja.x() + caja.width()) - x
        h = min(doc.height(), caja.y() + caja.height()) - y
        if w <= 0 or h <= 0:
            continue
        imagen = QImage(_bytes_capa(nodo, x, y, w, h), w, h, w * 4, _ARGB).copy()
        archivo = "%s.png" % re.sub(r"[^A-Za-z0-9_.-]+", "_", nodo.name()).strip("._")[:80]
        _guardar_png(imagen, carpeta / archivo)
        manifiesto.append({"capa": nodo.name(), "archivo": archivo, "x": x, "y": y, "ancho": w, "alto": h})
    (carpeta / "manifiesto.json").write_text(json.dumps({"capas": manifiesto}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"carpeta": str(carpeta), "exportadas": len(manifiesto)}


def capa_cuantizar(params):
    doc = _documento()

    def accion():
        nodo = _capa_pintable(doc, params.get("capa"), crear=False)
        ancho, alto = doc.width(), doc.height()
        crudo = bytes(nodo.pixelData(0, 0, ancho, alto))
        if params.get("paleta"):
            paleta = [_hex_a_rgba(color)[:3] for color in params["paleta"]]
        else:
            paleta = median_cut(crudo, int(params.get("colores") or 16))
            if not paleta:
                raise ErrorPuente("La capa no tiene píxeles opacos de los que sacar una paleta.")
        salida = quantize(crudo, ancho, alto, paleta, str(params.get("dither") or "none"))
        nodo.setPixelData(QByteArray(salida), 0, 0, ancho, alto)
        _refrescar(doc)
        return {"capa": nodo.name(), "paleta": ["#%02x%02x%02x" % tuple(color[:3]) for color in paleta]}

    return _con_historial(doc, "capa.cuantizar", accion)


def capa_intercambiar_colores(params):
    doc = _documento()
    pares = params.get("pares")
    if isinstance(pares, str):
        pares = json.loads(pares)
    if not isinstance(pares, list) or not pares:
        raise ErrorPuente("«pares» tiene que ser una lista de [origen, destino].")

    def accion():
        nodo = _capa_pintable(doc, params.get("capa"), crear=False)
        ancho, alto = doc.width(), doc.height()
        crudo = bytes(nodo.pixelData(0, 0, ancho, alto))
        cambios = [(_hex_a_rgba(origen), _hex_a_rgba(destino)) for origen, destino in pares]
        salida, cuenta = swap_colors(crudo, cambios, int(params.get("tolerancia") or 0))
        if cuenta:
            nodo.setPixelData(QByteArray(salida), 0, 0, ancho, alto)
            _refrescar(doc)
        return {"capa": nodo.name(), "pixeles": cuenta}

    return _con_historial(doc, "capa.intercambiar_colores", accion)


def capa_paleta_usada(params):
    doc = _documento()
    nodo = _encontrar(doc, params.get("capa"))
    ancho, alto = doc.width(), doc.height()
    crudo = _bytes_capa(nodo, 0, 0, ancho, alto)
    colores = used_colors(crudo, limit=int(params.get("maximo") or 64))
    return {"capa": nodo.name(), "colores": ["#%02x%02x%02x" % color for color in colores], "exacta": len(colores) < int(params.get("maximo") or 64)}


def hoja_cortar(params):
    from pathlib import Path

    doc = _documento()
    validar_exportacion(_arbol(doc))
    ancho_losa = _entero(params, "ancho_losa", None, 1)
    alto_losa = _entero(params, "alto_losa", ancho_losa, 1)
    celdas = tile_grid(doc.width(), doc.height(), ancho_losa, alto_losa, int(params.get("margen") or 0), int(params.get("espacio") or 0))
    if not celdas:
        raise ErrorPuente("No cabe ninguna loseta entera en el lienzo.")
    carpeta = carpeta_exportacion(params.get("carpeta"), doc.fileName(), "losetas")
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ErrorPuente("No pude crear la carpeta de losetas %s: %s" % (carpeta, exc)) from exc
    nodo = _encontrar(doc, params["capa"]) if params.get("capa") else None
    esperar_lienzo_libre(doc)
    guardadas = []
    for indice, (x, y, fila, columna) in enumerate(celdas):
        if nodo is not None:
            imagen = QImage(_bytes_capa(nodo, x, y, ancho_losa, alto_losa), ancho_losa, alto_losa, ancho_losa * 4, _ARGB).copy()
        else:
            imagen = doc.projection(x, y, ancho_losa, alto_losa)
        archivo = "losa_%03d.png" % indice
        _guardar_png(imagen.convertToFormat(_ARGB) if imagen is not None else imagen, carpeta / archivo)
        guardadas.append({"archivo": archivo, "fila": fila, "columna": columna, "x": x, "y": y})
    return {"carpeta": str(carpeta), "losetas": len(guardadas)}


HANDLERS = {
    "documento.crear": documento_crear,
    "documento.abrir": documento_abrir,
    "documento.guardar": documento_guardar,
    "documento.cerrar": documento_cerrar,
    "documento.propiedades": documento_propiedades,
    "documento.redimensionar": documento_redimensionar,
    "documento.guias": documento_guias,
    "captura.lienzo": captura_lienzo,
    "captura.capa": captura_capa,
    "captura.region": captura_region,
    "captura.fotograma": captura_fotograma,
    "capa.crear_raster": capa_crear_raster,
    "capa.crear_vector": capa_crear_vector,
    "capa.crear_grupo": capa_crear_grupo,
    "capa.crear_filtro": capa_crear_filtro,
    "capa.crear_mascara": capa_crear_mascara,
    "capa.listar": capa_listar,
    "capa.seleccionar": capa_seleccionar,
    "capa.renombrar": capa_renombrar,
    "capa.mover": capa_mover,
    "capa.opacidad": capa_opacidad,
    "capa.modo_fusion": capa_modo_fusion,
    "capa.visibilidad": capa_visibilidad,
    "capa.bloqueo": capa_bloqueo,
    "capa.duplicar": capa_duplicar,
    "capa.combinar": capa_combinar,
    "capa.borrar": capa_borrar,
    "capa.transformar": capa_transformar,
    "capa.referencia": capa_referencia,
    "pincel.listar": pincel_listar,
    "pincel.seleccionar": pincel_seleccionar,
    "pincel.tamano": pincel_tamano,
    "pincel.opacidad": pincel_opacidad,
    "pincel.color_frente": pincel_color_frente,
    "pincel.color_fondo": pincel_color_fondo,
    "trazo.linea": trazo_linea,
    "trazo.tinta": trazo_tinta,
    "forma.dibujar": forma_dibujar,
    "forma.rellenar": forma_rellenar,
    "forma.poligono": forma_poligono,
    "trazo.lote": trazo_lote,
    "seleccion.definir": seleccion_definir,
    "seleccion.modificar": seleccion_modificar,
    "filtro.aplicar": filtro_aplicar,
    "vector.anadir": vector_anadir,
    "vector.leer": vector_leer,
    "vector.modificar": vector_modificar,
    "paleta.colores": paleta_colores,
    "accion.listar": accion_listar,
    "animacion.fps": animacion_fps,
    "animacion.rango": animacion_rango,
    "animacion.fotograma": animacion_fotograma,
    "animacion.clave": animacion_clave,
    "animacion.cebolla": animacion_cebolla,
    "animacion.cebolla_configurar": animacion_cebolla_configurar,
    "capa.contorno": capa_contorno,
    "capas.exportar": capas_exportar,
    "capa.cuantizar": capa_cuantizar,
    "capa.intercambiar_colores": capa_intercambiar_colores,
    "capa.paleta_usada": capa_paleta_usada,
    "hoja.cortar": hoja_cortar,
}


def despachar_comando(metodo, params):
    if not isinstance(params, dict):
        raise ErrorPuente("Los parámetros deben ser un objeto.")
    funcion = HANDLERS.get(metodo)
    if funcion is None:
        raise ErrorPuente("Método desconocido: %s" % metodo)
    return funcion(params)


_FALTAN = [metodo for metodo in TODOS if metodo != "trazo.pintar" and metodo not in HANDLERS]
if _FALTAN:  # pragma: no cover - falla al cargar el complemento si el catálogo y los handlers se separan
    raise RuntimeError("Faltan handlers: %s" % ", ".join(_FALTAN))
