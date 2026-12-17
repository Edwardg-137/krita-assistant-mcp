"""Servidor MCP por stdio. Herramientas de Krita, respaldos y .design.md."""

import base64

from mcp.server.mcpserver import Image, MCPServer
from mcp.types import CallToolResult, TextContent

from krita_assistant_mcp import __version__
from krita_assistant_mcp.captura import serializar_captura
from krita_assistant_mcp.puente import ClientePuente, ErrorKrita
from krita_assistant_plugin.config import cargar_token, host_resuelto, puerto_resuelto
from krita_assistant_plugin.validacion import TrazoInvalido, validar_captura, validar_trazo

mcp = MCPServer(
    "krita-assistant",
    title="Asistente de Krita",
    version=__version__,
    log_level="WARNING",
    instructions=(
        "Asistente de dibujo para Krita. Las herramientas leen y pintan el documento abierto "
        "con trazos editables. Antes de un comando de escritura sobre un .kra del workspace se "
        "guarda una copia en .krita-backups/. Lee <trabajo>.design.md si existe: la instrucción "
        "del prompt manda sobre ese archivo, luego sobre el master enlazado y al final sobre los "
        "valores por defecto. Mira el lienzo antes y después de pintar. No hay generación de imágenes."
    ),
)


def _cliente() -> ClientePuente:
    try:
        return ClientePuente(host_resuelto(), puerto_resuelto(), cargar_token(crear=False))
    except ValueError as exc:
        raise ErrorKrita(str(exc), "Config") from exc


def texto_ping(datos: dict) -> str:
    documento = datos.get("documento")
    if not documento:
        detalle = "No hay un documento activo."
    else:
        detalle = "Documento «%s» (%s×%s px). Capa activa: %s." % (
            documento.get("nombre") or "sin nombre",
            documento.get("ancho"),
            documento.get("alto"),
            documento.get("capa_activa") or "ninguna",
        )
    return "Conectado a Krita %s. %s" % (datos.get("version_krita") or "desconocida", detalle)


def respuesta_captura(bruto: dict) -> CallToolResult:
    try:
        png = base64.b64decode(bruto["png_base64"], validate=True)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("La captura no trae un PNG en base64.") from exc
    lienzo = bruto.get("lienzo") or {}
    info = serializar_captura(
        png,
        origen=str(bruto.get("origen") or "documento"),
        ancho_lienzo=int(lienzo.get("ancho") or 0),
        alto_lienzo=int(lienzo.get("alto") or 0),
    )
    capa = bruto.get("capa")
    texto = "Captura del %s (%d×%d px, lienzo %d×%d)." % (
        info["origen"],
        info["ancho"],
        info["alto"],
        info["lienzo"]["ancho"],
        info["lienzo"]["alto"],
    )
    if capa:
        texto += " Capa: %s." % capa
    return CallToolResult(
        content=[
            TextContent(type="text", text=texto),
            Image(data=base64.b64decode(info["png_base64"]), format="png").to_image_content(),
        ]
    )


def texto_trazo(datos: dict) -> str:
    partes = ["Trazo pintado en la capa «%s» con paintPath." % (datos.get("capa") or "Boceto")]
    if datos.get("capa_creada"):
        partes.append("La capa se creó en esta llamada.")
    pasos = datos.get("pasos_nativos") or 0
    if pasos:
        partes.append(
            "Krita anotó %s paso(s) nativo(s). krita_deshacer los revierte juntos. El trazo es un solo paintPath."
            % pasos
        )
    else:
        partes.append("Krita no anotó el trazo en el historial nativo.")
    if datos.get("preset"):
        partes.append("Pincel: %s." % datos["preset"])
    if datos.get("oculta"):
        partes.append("La capa está oculta.")
    if datos.get("aviso_captura"):
        partes.append("No se pudo capturar después del trazo: %s" % datos["aviso_captura"])
    return " ".join(partes)


def respuesta_trazo(bruto: dict) -> CallToolResult:
    contenido = [TextContent(type="text", text=texto_trazo(bruto))]
    if bruto.get("captura"):
        contenido.extend(respuesta_captura(bruto["captura"]).content)
    return CallToolResult(content=contenido)


def preparar_trazo(
    puntos,
    nombre_capa="Boceto",
    color="#1a1a1a",
    tamano=8.0,
    opacidad=1.0,
    preset=None,
    incluir_captura=True,
) -> dict:
    return validar_trazo(
        {
            "puntos": puntos,
            "nombre_capa": nombre_capa,
            "color": color,
            "tamano": tamano,
            "opacidad": opacidad,
            "preset": preset,
            "incluir_captura": incluir_captura,
        }
    )


def pintar_trazo(
    puntos,
    nombre_capa="Boceto",
    color="#1a1a1a",
    tamano=8.0,
    opacidad=1.0,
    preset=None,
    incluir_captura=True,
) -> CallToolResult:
    datos = preparar_trazo(puntos, nombre_capa, color, tamano, opacidad, preset, incluir_captura)
    return respuesta_trazo(_cliente().llamar("trazo.pintar", datos))


@mcp.tool()
def krita_ping() -> str:
    """Comprueba el puente con Krita y devuelve la versión y el documento activo."""
    try:
        return texto_ping(_cliente().llamar("ping", {}))
    except ErrorKrita as exc:
        raise RuntimeError(str(exc)) from exc


@mcp.tool()
def krita_capturar_lienzo(origen: str = "documento", tamano_maximo: int = 1280) -> CallToolResult:
    """Captura el documento o la capa activa en PNG para ver el lienzo.

    origen: «documento» (la composición) o «capa» (la capa activa).
    """
    origen, tamano_maximo = validar_captura(origen, tamano_maximo)
    try:
        bruto = _cliente().llamar("lienzo.capturar", {"origen": origen, "tamano_maximo": tamano_maximo})
    except ErrorKrita as exc:
        raise RuntimeError(str(exc)) from exc
    return respuesta_captura(bruto)


@mcp.tool()
def krita_pintar_trazo(
    puntos: list[list[float]],
    nombre_capa: str = "Boceto",
    color: str = "#1a1a1a",
    tamano: float = 8.0,
    opacidad: float = 1.0,
    preset: str | None = None,
    incluir_captura: bool = True,
) -> CallToolResult:
    """Pinta un trazo con el motor de pinceles en una capa raster.

    Crea la capa si no existe, o selecciona la del mismo nombre. Apaga Instant
    Preview mientras pinta, espera a que el lienzo quede libre y usa
    Node.paintPath, así el trazo queda en un solo paso nativo de historial.
    """
    try:
        return pintar_trazo(puntos, nombre_capa, color, tamano, opacidad, preset, incluir_captura)
    except (TrazoInvalido, ErrorKrita, ValueError) as exc:
        raise RuntimeError(str(exc)) from exc


@mcp.tool()
def krita_deshacer() -> str:
    """Deshace el último paso de IA con la pila del complemento y el historial nativo de Krita.

    Si el documento cambió a mano después de ese paso, no deshace.
    """
    try:
        resultado = _cliente().llamar("historial.deshacer", {})
    except ErrorKrita as exc:
        raise RuntimeError(str(exc)) from exc
    return str(resultado.get("mensaje") or "Se deshizo el último paso.")


@mcp.prompt(
    name="boceto",
    title="Boceto",
    description="Dibuja un boceto simple en una capa raster nueva y vuelve a mirar el lienzo.",
)
def boceto(indicacion: str = "masas generales, línea de acción y encuadre") -> str:
    """Dibuja un boceto simple en una capa raster nueva y comprueba el lienzo."""
    return (
        "Eres el asistente de dibujo dentro de Krita. El usuario pide un boceto: %s.\n\n"
        "Haz solo el boceto. No entintes, no colorees y no modifiques capas de lineart ni de color. "
        "No generes imágenes: el resultado son trazos editables en Krita.\n\n"
        "Pasos:\n"
        "1. Llama a krita_capturar_lienzo para ver el documento activo.\n"
        "2. Llama a krita_pintar_trazo con nombre_capa «Boceto» y puntos [x, y] del boceto "
        "(línea de acción y masas generales). La herramienta crea la capa raster si no existe "
        "y pinta con el motor de pinceles mediante paintPath, un solo Ctrl+Z por llamada.\n"
        "3. Vuelve a llamar a krita_capturar_lienzo y compara proporciones y encuadre con lo pedido.\n"
        "4. Si el boceto no corresponde, llama a krita_deshacer y corrige con otro trazo.\n"
        % indicacion
    )


from krita_assistant_mcp.herramientas import registrar_herramientas

registrar_herramientas(mcp)


def main() -> None:
    mcp.run(transport="stdio")
