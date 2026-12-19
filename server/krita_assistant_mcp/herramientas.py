"""Herramientas MCP de la etapa 2. Cada operación del catálogo es una herramienta."""

import inspect
import json

from krita_assistant_mcp.animar import (
    ErrorAnimar,
    animar_avanzar as _animar_avanzar,
    animar_cancelar as _animar_cancelar,
    animar_estado as _animar_estado,
    animar_iniciar as _animar_iniciar,
)
from krita_assistant_mcp.ciclo import ejecutar_etapa
from krita_assistant_mcp.diseno import ErrorDiseno, crear_o_actualizar, leer, registrar_accion
from krita_assistant_mcp.etapas import ErrorEtapa, resolver as resolver_etapa
from krita_assistant_mcp.exportar import ErrorExportar, exportar_documento
from krita_assistant_mcp.flujo import cliente_por_defecto, ejecutar
from krita_assistant_mcp.puente import ErrorKrita
from krita_assistant_mcp.respaldos import ErrorRespaldo, respaldar_si_aplica
from krita_assistant_mcp.rutas import workspace_actual
from krita_assistant_plugin.catalogo import TODOS, nombre_herramienta
from krita_assistant_plugin.pinceles import PresetAmbiguo, PresetAusente
from krita_assistant_plugin.referencias import ErrorReferencia
from mcp.server.mcpserver.exceptions import ToolError

_FALLOS = (
    ErrorKrita,
    ErrorRespaldo,
    ErrorReferencia,
    ErrorDiseno,
    ErrorEtapa,
    ErrorAnimar,
    ErrorExportar,
    PresetAusente,
    PresetAmbiguo,
    ValueError,
)


def _texto(resultado) -> str:
    return json.dumps(resultado, ensure_ascii=False)


def _correr(metodo, params):
    try:
        return _texto(ejecutar(metodo, params))
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc


def _firma(campos):
    parametros = []
    for nombre, tipo, defecto in campos:
        if defecto is _REQUERIDO:
            parametros.append(inspect.Parameter(nombre, inspect.Parameter.KEYWORD_ONLY, annotation=tipo))
        else:
            parametros.append(
                inspect.Parameter(nombre, inspect.Parameter.KEYWORD_ONLY, default=defecto, annotation=tipo)
            )
    return inspect.Signature(parametros, return_annotation=str)


class _Requerido:
    pass


_REQUERIDO = _Requerido()

# (nombre, tipo, defecto). Sin defecto obligatorio: _REQUERIDO.
PARAMETROS = {
    "documento.crear": [("ancho", int, 1920), ("alto", int, 1080), ("nombre", str, "Sin título"), ("resolucion_ppp", float, 300.0)],
    "documento.abrir": [("ruta", str, _REQUERIDO)],
    "documento.guardar": [("ruta", str | None, None)],
    "documento.cerrar": [("guardar", bool, False), ("ruta", str | None, None)],
    "documento.propiedades": [],
    "documento.redimensionar": [("ancho", int, _REQUERIDO), ("alto", int, _REQUERIDO), ("x", int, 0), ("y", int, 0)],
    "captura.lienzo": [("tamano_maximo", int, 1280)],
    "captura.capa": [("capa", str | None, None), ("tamano_maximo", int, 1280)],
    "captura.region": [("x", int, 0), ("y", int, 0), ("ancho", int | None, None), ("alto", int | None, None), ("capa", str | None, None), ("tamano_maximo", int, 1280)],
    "captura.fotograma": [("fotograma", int, _REQUERIDO), ("tamano_maximo", int, 1280), ("capa", str | None, None)],
    "capa.crear_raster": [("nombre", str, "Capa"), ("padre", str | None, None)],
    "capa.crear_vector": [("nombre", str, "Vector"), ("padre", str | None, None)],
    "capa.crear_grupo": [("nombre", str, "Grupo"), ("padre", str | None, None)],
    "capa.crear_filtro": [("filtro", str, _REQUERIDO), ("nombre", str, "Filtro"), ("parametros", str | None, None), ("padre", str | None, None)],
    "capa.crear_mascara": [("nombre", str, "Máscara"), ("filtro", str | None, None), ("tipo", str | None, None), ("capa", str | None, None), ("parametros", str | None, None)],
    "capa.listar": [],
    "capa.seleccionar": [("capa", str, _REQUERIDO)],
    "capa.renombrar": [("capa", str, _REQUERIDO), ("nombre", str, _REQUERIDO)],
    "capa.mover": [("capa", str, _REQUERIDO), ("destino", str | None, None), ("padre", str | None, None), ("debajo_de", str | None, None), ("x", int | None, None), ("y", int | None, None), ("dx", int | None, None), ("dy", int | None, None)],
    "capa.opacidad": [("capa", str, _REQUERIDO), ("opacidad", float, _REQUERIDO)],
    "capa.modo_fusion": [("capa", str, _REQUERIDO), ("modo", str | None, None), ("heredar_alfa", bool | None, None)],
    "capa.visibilidad": [("capa", str, _REQUERIDO), ("visible", bool, True)],
    "capa.bloqueo": [("capa", str, _REQUERIDO), ("bloqueada", bool, True)],
    "capa.duplicar": [("capa", str, _REQUERIDO), ("nombre", str | None, None)],
    "capa.combinar": [("capa", str, _REQUERIDO)],
    "capa.borrar": [("capa", str, _REQUERIDO)],
    "pincel.listar": [("filtro", str | None, None)],
    "pincel.seleccionar": [("preset", str | None, None), ("rol", str | None, None)],
    "pincel.tamano": [("tamano", float, _REQUERIDO)],
    "pincel.opacidad": [("opacidad", float, _REQUERIDO)],
    "pincel.color_frente": [("color", str, _REQUERIDO)],
    "pincel.color_fondo": [("color", str, _REQUERIDO)],
    "trazo.pintar": [("puntos", list, _REQUERIDO), ("nombre_capa", str, "Boceto"), ("color", str, "#1a1a1a"), ("tamano", float, 8.0), ("opacidad", float, 1.0), ("preset", str | None, None), ("rol", str | None, None), ("incluir_captura", bool, True)],
    "trazo.linea": [("puntos", list, _REQUERIDO), ("capa", str | None, None), ("rol", str | None, None), ("preset", str | None, None), ("tamano", float | None, None), ("opacidad", float | None, None), ("color", str | None, None)],
    "forma.dibujar": [("formas", str, _REQUERIDO), ("capa", str | None, None), ("nombre", str | None, None)],
    "forma.rellenar": [("capa", str | None, None), ("color", str | None, None), ("x", int | None, None), ("y", int | None, None), ("ancho", int | None, None), ("alto", int | None, None), ("nombre", str | None, None)],
    "seleccion.definir": [("tipo", str, "rect"), ("x", int | None, None), ("y", int | None, None), ("ancho", int | None, None), ("alto", int | None, None)],
    "seleccion.modificar": [("operacion", str, _REQUERIDO), ("cantidad", int, 1)],
    "filtro.aplicar": [("nombre", str, _REQUERIDO), ("capa", str | None, None), ("parametros", str | None, None)],
    "capa.transformar": [("capa", str, _REQUERIDO), ("escala_x", float | None, None), ("escala_y", float | None, None), ("grados", float | None, None)],
    "vector.anadir": [("svg", str, _REQUERIDO), ("capa", str | None, None), ("nombre", str | None, None)],
    "vector.leer": [("capa", str | None, None)],
    "vector.modificar": [("svg", str, _REQUERIDO), ("capa", str | None, None), ("nombres", str | None, None)],
    "paleta.colores": [("nombre", str, _REQUERIDO)],
    "documento.guias": [("horizontal", list | None, None), ("vertical", list | None, None), ("visible", bool | None, None), ("limpiar", bool, False)],
    "accion.listar": [("filtro", str | None, None), ("nombre", str | None, None), ("limite", int, 200)],
    "animacion.fps": [("fps", int, _REQUERIDO)],
    "animacion.rango": [("inicio", int | None, None), ("fin", int | None, None)],
    "animacion.fotograma": [("fotograma", int, _REQUERIDO)],
    "animacion.clave": [("accion", str, _REQUERIDO), ("fotograma", int, _REQUERIDO), ("capa", str | None, None)],
    "animacion.cebolla": [("activo", bool | None, None)],
    "animacion.cebolla_configurar": [("fotogramas_previos", int | None, None), ("fotogramas_siguientes", int | None, None), ("opacidad", int | None, None)],
    "capa.contorno": [("capa", str, _REQUERIDO), ("grosor", int, 1), ("color", str, "#000000"), ("nombre", str | None, None), ("umbral", int, 128), ("forma", str, "round")],
    "trazo.tinta": [("puntos", list, _REQUERIDO), ("capa", str | None, None), ("rol", str | None, None), ("preset", str | None, None), ("tamano", float | None, None), ("opacidad", float | None, None), ("color", str | None, None)],
    "capas.exportar": [("carpeta", str, "capas")],
    "capa.cuantizar": [("capa", str, _REQUERIDO), ("colores", int, 16), ("paleta", list | None, None), ("dither", str, "none")],
    "capa.intercambiar_colores": [("capa", str, _REQUERIDO), ("pares", str, _REQUERIDO), ("tolerancia", int, 0)],
    "capa.paleta_usada": [("capa", str | None, None), ("maximo", int, 64)],
    "hoja.cortar": [("ancho_losa", int, _REQUERIDO), ("alto_losa", int | None, None), ("carpeta", str, "losetas"), ("margen", int, 0), ("espacio", int, 0), ("capa", str | None, None)],
}

DESCRIPCIONES = {
    "documento.crear": "Crea un documento RGBA de 8 bits.",
    "documento.abrir": "Abre un .kra de la carpeta de trabajo.",
    "documento.guardar": "Guarda el documento. Si ya existe en el workspace, antes se copia a .krita-backups/.",
    "documento.cerrar": "Cierra el documento. Con guardar=true lo guarda, después del respaldo.",
    "documento.propiedades": "Devuelve tamaño, archivo y el árbol de capas del documento activo.",
    "documento.redimensionar": "Cambia el tamaño del lienzo.",
    "captura.lienzo": "Captura el lienzo completo en PNG.",
    "captura.capa": "Captura la capa indicada, o la activa.",
    "captura.region": "Captura un rectángulo del lienzo o de una capa.",
    "captura.fotograma": "Captura un fotograma de la línea de tiempo y vuelve al fotograma anterior.",
    "capa.crear_raster": "Crea una capa raster (paintlayer).",
    "capa.crear_vector": "Crea una capa vectorial.",
    "capa.crear_grupo": "Crea un grupo de capas.",
    "capa.crear_filtro": "Crea una capa de filtro.",
    "capa.crear_mascara": "Crea una máscara de filtro o, con tipo=transparencia, una máscara de transparencia.",
    "capa.listar": "Lista las capas de abajo arriba, con hijos.",
    "capa.seleccionar": "Activa una capa por nombre o id.",
    "capa.renombrar": "Cambia el nombre de una capa.",
    "capa.mover": "Mueve una capa en el lienzo (x, y) o en la pila (destino: arriba, abajo, subir, bajar). debajo_de la deja justo bajo otra capa.",
    "capa.opacidad": "Fija la opacidad de una capa entre 0 y 1.",
    "capa.modo_fusion": "Fija el modo de fusión de una capa, por ejemplo multiply o normal. heredar_alfa la recorta con la capa de debajo.",
    "capa.visibilidad": "Muestra u oculta una capa.",
    "capa.bloqueo": "Bloquea o desbloquea una capa.",
    "capa.duplicar": "Duplica una capa.",
    "capa.combinar": "Combina la capa con la de debajo.",
    "capa.borrar": "Borra una capa.",
    "pincel.listar": "Lista los presets de pincel instalados, por nombre exacto.",
    "pincel.seleccionar": "Selecciona un preset por nombre exacto o por rol (boceto, tinta, relleno, sombra, detalle, borrador).",
    "pincel.tamano": "Cambia el tamaño del pincel activo.",
    "pincel.opacidad": "Cambia la opacidad de pintura del pincel, entre 0 y 1.",
    "pincel.color_frente": "Fija el color frontal. Acepta #RGB o #RRGGBB.",
    "pincel.color_fondo": "Fija el color de fondo. Acepta #RGB o #RRGGBB.",
    "trazo.pintar": "Pinta con paintPath: un solo paso nativo, un Ctrl+Z. Los puntos son [x, y], sin presión.",
    "trazo.linea": "Pinta con paintLine y presión variable. Cada tramo es un paso nativo; krita_deshacer los quita todos. Apaga Instant Preview mientras pinta.",
    "forma.dibujar": "Dibuja formas (linea, rect, elipse) en una capa raster. «formas» es un JSON.",
    "forma.rellenar": "Rellena la selección o un rectángulo. Sin color, borra esa zona.",
    "seleccion.definir": "Define la selección: rect, elipse, todo o ninguna.",
    "seleccion.modificar": "Modifica la selección: invertir, crecer, encoger o suavizar.",
    "filtro.aplicar": "Aplica un filtro de Krita a una capa raster. «parametros» es un JSON de ajustes.",
    "capa.transformar": "Escala o rota una capa.",
    "vector.anadir": "Añade formas SVG editables a una capa vectorial. Sin recursos externos.",
    "vector.leer": "Lee las formas SVG de una capa vectorial.",
    "vector.modificar": "Sustituye formas SVG. nombres=todas quita las actuales y añade el SVG nuevo.",
    "paleta.colores": "Lee los colores de una paleta de Krita.",
    "documento.guias": "Lee o escribe las guías horizontales y verticales.",
    "accion.listar": "Lista acciones de Krita. Si pasas nombre, ejecuta esa acción.",
    "animacion.fps": "Fija los fotogramas por segundo.",
    "animacion.rango": "Fija el rango de fotogramas del clip y de la reproducción.",
    "animacion.fotograma": "Mueve la línea de tiempo a un fotograma.",
    "animacion.clave": "Inserta, copia o borra un fotograma clave en una capa raster. accion: insertar, copiar o borrar.",
    "animacion.cebolla": "Activa o desactiva el papel cebolla. Sin activo, alterna el estado.",
    "animacion.cebolla_configurar": "Configura fotogramas previos, siguientes y opacidad del papel cebolla.",
    "capa.contorno": "Crea una capa de contorno debajo de la capa indicada.",
    "trazo.tinta": "Entintado asistido con paintLine y presión. Un krita_deshacer revierte el trazo entero.",
    "capas.exportar": "Exporta cada capa visible a PNG. Rechaza el trabajo si hay capas de referencia visibles o desbloqueadas.",
    "capa.cuantizar": "Reduce los colores de una capa a una paleta.",
    "capa.intercambiar_colores": "Sustituye colores. «pares» es un JSON [[\"#ff0000\", \"#0000ff\"]].",
    "capa.paleta_usada": "Lista los colores que usa una capa.",
    "hoja.cortar": "Corta el lienzo o una capa en losetas PNG. También exige las capas de referencia ocultas y bloqueadas.",
}


def _construir(metodo):
    campos = PARAMETROS[metodo]
    descripcion = DESCRIPCIONES[metodo]

    def funcion(**kwargs):
        return _correr(metodo, kwargs)

    funcion.__name__ = nombre_herramienta(metodo)
    funcion.__doc__ = descripcion
    funcion.__signature__ = _firma(campos)
    funcion.__annotations__ = {parametro.name: parametro.annotation for parametro in funcion.__signature__.parameters.values()}
    funcion.__annotations__["return"] = str
    return funcion, descripcion


def design_leer(ruta: str) -> str:
    """Lee <trabajo>.design.md y, si está enlazado, el master. La precedencia efectiva ya viene resuelta."""
    try:
        return _texto(leer(ruta, workspace_actual()))
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc


def design_crear_o_actualizar(
    ruta: str,
    titulo: str | None = None,
    master: str | None = None,
    tipo: str | None = None,
    lienzo: str | None = None,
    fps: str | None = None,
    sujeto: str | None = None,
    estilo: str | None = None,
    proporciones: str | None = None,
    referencias: str | None = None,
    pendientes: str | None = None,
    decision: str | None = None,
    pincel_rol: str | None = None,
    pincel_preset: str | None = None,
    paleta: list | dict | str | None = None,
    crear_master: bool = False,
) -> str:
    """Crea o actualiza el .design.md. No borra decisiones ni el texto que ya estaba."""
    cambios = {
        clave: valor
        for clave, valor in {
            "titulo": titulo,
            "master": master,
            "tipo": tipo,
            "lienzo": lienzo,
            "fps": fps,
            "sujeto": sujeto,
            "estilo": estilo,
            "proporciones": proporciones,
            "referencias": referencias,
            "pendientes": pendientes,
            "decision": decision,
            "paleta": paleta,
        }.items()
        if valor is not None
    }
    if pincel_rol and pincel_preset is not None:
        cambios["pinceles"] = {pincel_rol: {"preset": pincel_preset}}
    try:
        return _texto(crear_o_actualizar(ruta, cambios, workspace_actual(), crear_master=crear_master))
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc


def design_registrar_accion(
    ruta: str,
    comando: str,
    capas: list | None = None,
    respaldo: str | None = None,
    nota: str | None = None,
) -> str:
    """Añade una línea a ## Registro con fecha, hora, comando, capas y respaldo."""
    try:
        return _texto(registrar_accion(ruta, comando, capas, respaldo, nota or "", workspace=workspace_actual()))
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc


def krita_respaldar() -> str:
    """Copia el .kra abierto a .krita-backups/<nombre>_YYYY-MM-DD_HH-MM-SS.kra."""
    try:
        info = cliente_por_defecto().llamar("documento.propiedades", {})
        destino = respaldar_si_aplica(info, workspace_actual())
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc
    if destino is None:
        raise ToolError("No hay un .kra guardado en la carpeta de trabajo que respaldar.")
    return _texto({"respaldo": str(destino)})


def krita_capa_referencia(nombre: str, capa: str | None = None) -> str:
    """Crea o marca una capa de referencia: prefijo «referencia:», bloqueada y oculta."""
    return _correr("capa.referencia", {"nombre": nombre, "capa": capa})


def etapa_resolver(
    comando: str,
    ruta: str | None = None,
    tipo: str | None = None,
    tipo_capa: str | None = None,
    trazo: str | None = None,
    rol: str | None = None,
    preset: str | None = None,
    presion: bool | str | None = None,
    estilo: str | None = None,
    nombre_capa: str | None = None,
) -> str:
    """Resuelve capa, trazo, rol y presión de una etapa sin tocar Krita ni el .kra."""
    try:
        return _texto(
            resolver_etapa(
                comando,
                ruta=ruta,
                tipo=tipo,
                capa=tipo_capa,
                trazo=trazo,
                rol=rol,
                preset=preset,
                presion=presion,
                estilo=estilo,
                nombre_capa=nombre_capa,
                workspace=workspace_actual(),
            )
        )
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc


def etapa_ejecutar(
    comando: str,
    ruta: str | None = None,
    indicacion: str | None = None,
    tipo: str | None = None,
    tipo_capa: str | None = None,
    trazo: str | None = None,
    rol: str | None = None,
    preset: str | None = None,
    presion: bool | str | None = None,
    nombre_capa: str | None = None,
    puntos: list | None = None,
    svg: str | None = None,
    color: str | None = None,
    tamano: float | None = None,
    opacidad: float | None = None,
    zonas: list | None = None,
    estilo: str | None = None,
    master: str | None = None,
    crear_master: bool = False,
    preparar_lienzo: bool = False,
    grupos: list | None = None,
    ancho: int | None = None,
    alto: int | None = None,
    titulo: str | None = None,
    lienzo: str | None = None,
    sujeto: str | None = None,
    proporciones: str | None = None,
    referencias: str | None = None,
    pendientes: str | None = None,
    decision: str | None = None,
    paleta: list | dict | str | None = None,
    fps: str | None = None,
    capas_captura: list | None = None,
    modo_fusion: str | None = None,
    heredar_alfa: bool | None = None,
    trazos: list | None = None,
    curva: bool | str | None = None,
    anatomia: bool | str | dict | None = None,
    fotogramas: list | None = None,
    inicio: int | None = None,
    fin: int | None = None,
    ritmo: str | None = None,
    duracion: str | None = None,
    modo: str | None = None,
    alterar_claves: bool = False,
    claves: list | None = None,
    smears: list | None = None,
    borrar_claves: list | None = None,
    pausas: list | None = None,
    aceleracion: bool = False,
    frenado: bool = False,
    columnas: int | None = None,
    filas: int | None = None,
    formatos: list | None = None,
    nombre_salida: str | None = None,
    carpeta: str | None = None,
) -> str:
    """Ejecuta un comando de dibujo, animación o revisión.

    Los de escritura leen el diseño, respaldan el .kra, capturan, pintan con el rol
    resuelto, vuelven a capturar y anotan ## Registro. /revisar solo lee y captura.
    /exportar valida referencias y guías. /animar no corre aquí: usa animar_iniciar.
    Si hay una sesión /animar en esperando_aprobacion, la etapa siguiente se rechaza.
    """
    try:
        return _texto(
            ejecutar_etapa(
                comando,
                ruta=ruta,
                indicacion=indicacion,
                tipo=tipo,
                tipo_capa=tipo_capa,
                trazo=trazo,
                rol=rol,
                preset=preset,
                presion=presion,
                nombre_capa=nombre_capa,
                puntos=puntos,
                svg=svg,
                color=color,
                tamano=tamano,
                opacidad=opacidad,
                zonas=zonas,
                estilo=estilo,
                master=master,
                crear_master=crear_master,
                preparar_lienzo=preparar_lienzo,
                grupos=grupos,
                ancho=ancho,
                alto=alto,
                titulo=titulo,
                lienzo=lienzo,
                sujeto=sujeto,
                proporciones=proporciones,
                referencias=referencias,
                pendientes=pendientes,
                decision=decision,
                paleta=paleta,
                fps=fps,
                capas_captura=capas_captura,
                modo_fusion=modo_fusion,
                heredar_alfa=heredar_alfa,
                trazos=trazos,
                curva=curva,
                anatomia=anatomia,
                fotogramas=fotogramas,
                inicio=inicio,
                fin=fin,
                ritmo=ritmo,
                duracion=duracion,
                modo=modo,
                alterar_claves=alterar_claves,
                claves=claves,
                smears=smears,
                borrar_claves=borrar_claves,
                pausas=pausas,
                aceleracion=aceleracion,
                frenado=frenado,
                columnas=columnas,
                filas=filas,
                formatos=formatos,
                nombre_salida=nombre_salida,
                carpeta=carpeta,
                workspace=workspace_actual(),
            )
        )
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc


def _pedido_animacion(
    indicacion,
    ruta,
    tipo,
    tipo_capa,
    trazo,
    rol,
    preset,
    presion,
    nombre_capa,
    color,
    tamano,
    opacidad,
    fps,
    fotogramas,
    inicio,
    fin,
    ritmo,
    duracion,
    modo,
    alterar_claves,
    claves,
    smears,
    borrar_claves,
    pausas,
    aceleracion,
    frenado,
    formatos,
    columnas,
    filas,
    nombre_salida,
    carpeta,
):
    return {
        "indicacion": indicacion,
        "ruta": ruta,
        "tipo": tipo,
        "tipo_capa": tipo_capa,
        "trazo": trazo,
        "rol": rol,
        "preset": preset,
        "presion": presion,
        "nombre_capa": nombre_capa,
        "color": color,
        "tamano": tamano,
        "opacidad": opacidad,
        "fps": fps,
        "fotogramas": fotogramas,
        "inicio": inicio,
        "fin": fin,
        "ritmo": ritmo,
        "duracion": duracion,
        "modo": modo,
        "alterar_claves": alterar_claves,
        "claves": claves,
        "smears": smears,
        "borrar_claves": borrar_claves,
        "pausas": pausas,
        "aceleracion": aceleracion,
        "frenado": frenado,
        "formatos": formatos,
        "columnas": columnas,
        "filas": filas,
        "nombre_salida": nombre_salida,
        "carpeta": carpeta,
        "workspace": workspace_actual(),
    }


def animar_iniciar(
    etapas: list | None = None,
    completo: bool = False,
    indicacion: str | None = None,
    ruta: str | None = None,
    tipo: str | None = None,
    tipo_capa: str | None = None,
    trazo: str | None = None,
    rol: str | None = None,
    preset: str | None = None,
    presion: bool | str | None = None,
    nombre_capa: str | None = None,
    color: str | None = None,
    tamano: float | None = None,
    opacidad: float | None = None,
    fps: str | None = None,
    fotogramas: list | None = None,
    inicio: int | None = None,
    fin: int | None = None,
    ritmo: str | None = None,
    duracion: str | None = None,
    modo: str | None = None,
    alterar_claves: bool = False,
    claves: list | None = None,
    smears: list | None = None,
    borrar_claves: list | None = None,
    pausas: list | None = None,
    aceleracion: bool = False,
    frenado: bool = False,
    formatos: list | None = None,
    columnas: int | None = None,
    filas: int | None = None,
    nombre_salida: str | None = None,
    carpeta: str | None = None,
) -> str:
    """Abre /animar, corre la primera etapa y deja la sesión en esperando_aprobacion.

    Devuelve el approval_token de un solo uso, la captura y el resumen. Sin etapas,
    el flujo es poses-clave, transicion, timing y limpieza. Con completo, incluye el dibujo y exportar.
    """
    try:
        return _texto(
            _animar_iniciar(
                etapas,
                completo,
                **_pedido_animacion(
                    indicacion,
                    ruta,
                    tipo,
                    tipo_capa,
                    trazo,
                    rol,
                    preset,
                    presion,
                    nombre_capa,
                    color,
                    tamano,
                    opacidad,
                    fps,
                    fotogramas,
                    inicio,
                    fin,
                    ritmo,
                    duracion,
                    modo,
                    alterar_claves,
                    claves,
                    smears,
                    borrar_claves,
                    pausas,
                    aceleracion,
                    frenado,
                    formatos,
                    columnas,
                    filas,
                    nombre_salida,
                    carpeta,
                ),
            )
        )
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc


def animar_avanzar(
    approval_token: str | None = None,
    indicacion: str | None = None,
    ruta: str | None = None,
    tipo: str | None = None,
    tipo_capa: str | None = None,
    trazo: str | None = None,
    rol: str | None = None,
    preset: str | None = None,
    presion: bool | str | None = None,
    nombre_capa: str | None = None,
    color: str | None = None,
    tamano: float | None = None,
    opacidad: float | None = None,
    fps: str | None = None,
    fotogramas: list | None = None,
    inicio: int | None = None,
    fin: int | None = None,
    ritmo: str | None = None,
    duracion: str | None = None,
    modo: str | None = None,
    alterar_claves: bool = False,
    claves: list | None = None,
    smears: list | None = None,
    borrar_claves: list | None = None,
    pausas: list | None = None,
    aceleracion: bool = False,
    frenado: bool = False,
    formatos: list | None = None,
    columnas: int | None = None,
    filas: int | None = None,
    nombre_salida: str | None = None,
    carpeta: str | None = None,
) -> str:
    """Aprueba la etapa en curso con el approval_token vigente y corre la siguiente, o cierra la sesión.

    Un token ausente, inválido o ya usado se rechaza y la sesión no avanza.
    """
    try:
        return _texto(
            _animar_avanzar(
                approval_token,
                **_pedido_animacion(
                    indicacion,
                    ruta,
                    tipo,
                    tipo_capa,
                    trazo,
                    rol,
                    preset,
                    presion,
                    nombre_capa,
                    color,
                    tamano,
                    opacidad,
                    fps,
                    fotogramas,
                    inicio,
                    fin,
                    ritmo,
                    duracion,
                    modo,
                    alterar_claves,
                    claves,
                    smears,
                    borrar_claves,
                    pausas,
                    aceleracion,
                    frenado,
                    formatos,
                    columnas,
                    filas,
                    nombre_salida,
                    carpeta,
                ),
            )
        )
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc


def animar_estado(ruta: str | None = None) -> str:
    """Devuelve el estado de la sesión /animar, el token vigente y la etapa siguiente.

    Si el proceso se reinició, `ruta` (el .design.md) recupera la sesión guardada a su lado.
    """
    try:
        return _texto(_animar_estado(ruta=ruta, workspace=workspace_actual()))
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc


def animar_cancelar() -> str:
    """Cierra la sesión /animar e invalida el approval_token."""
    try:
        return _texto(_animar_cancelar())
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc


def exportar_ejecutar(
    ruta: str | None = None,
    tipo: str | None = None,
    formatos: list | None = None,
    fps: str | None = None,
    columnas: int | None = None,
    filas: int | None = None,
    nombre: str | None = None,
    carpeta: str | None = None,
    inicio: int | None = None,
    fin: int | None = None,
    indicacion: str | None = None,
) -> str:
    """Exporta el documento sin tocar el .kra.

    Rechaza el trabajo si hay una capa referencia: o una guía marcada visible o desbloqueada.
    En animación, por defecto: secuencia PNG, spritesheet y MP4. En dibujo estático: PNG.
    """
    try:
        return _texto(
            exportar_documento(
                ruta=ruta,
                tipo=tipo,
                formatos=formatos,
                fps=fps,
                columnas=columnas,
                filas=filas,
                nombre=nombre,
                carpeta=carpeta,
                inicio=inicio,
                fin=fin,
                indicacion=indicacion,
                workspace=workspace_actual(),
            )
        )
    except _FALLOS as exc:
        raise ToolError(str(exc)) from exc


def registrar_herramientas(mcp) -> None:
    if set(PARAMETROS) != set(TODOS):
        faltan = sorted(set(TODOS) - set(PARAMETROS))
        sobran = sorted(set(PARAMETROS) - set(TODOS))
        raise RuntimeError("El catálogo y las herramientas no coinciden. Faltan %s. Sobran %s." % (faltan, sobran))
    for metodo in TODOS:
        funcion, descripcion = _construir(metodo)
        mcp.add_tool(funcion, name=nombre_herramienta(metodo), description=descripcion, structured_output=False)
    mcp.add_tool(design_leer, structured_output=False)
    mcp.add_tool(design_crear_o_actualizar, structured_output=False)
    mcp.add_tool(design_registrar_accion, structured_output=False)
    mcp.add_tool(krita_respaldar, structured_output=False)
    mcp.add_tool(krita_capa_referencia, structured_output=False)
    mcp.add_tool(etapa_resolver, structured_output=False)
    mcp.add_tool(etapa_ejecutar, structured_output=False)
    mcp.add_tool(animar_iniciar, structured_output=False)
    mcp.add_tool(animar_avanzar, structured_output=False)
    mcp.add_tool(animar_estado, structured_output=False)
    mcp.add_tool(animar_cancelar, structured_output=False)
    mcp.add_tool(exportar_ejecutar, structured_output=False)
