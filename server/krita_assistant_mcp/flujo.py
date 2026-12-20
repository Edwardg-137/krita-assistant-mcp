"""Respaldo, diseño y resolución de pinceles antes de hablar con Krita."""

from pathlib import Path

from krita_assistant_mcp.diseno import ErrorDiseno, leer, registrar_accion
from krita_assistant_mcp.puente import ErrorKrita
from krita_assistant_mcp.respaldos import ErrorRespaldo, respaldar_si_aplica
from krita_assistant_mcp.rutas import (
    dentro_del_workspace,
    resolver_carpeta_salida,
    workspace_actual,
    workspace_del_documento,
)
from krita_assistant_plugin.catalogo import EXPORTACIONES, requiere_respaldo, valida_referencias
from krita_assistant_plugin.pinceles import resolver_rol
from krita_assistant_plugin.referencias import ErrorReferencia, validar_exportacion


def cliente_por_defecto():
    from krita_assistant_mcp.servidor import _cliente

    return _cliente()


def _propiedades(cliente):
    try:
        return cliente.llamar("documento.propiedades", {})
    except ErrorKrita as exc:
        mensaje = str(exc).lower()
        if "documento activo" in mensaje or "no hay un documento" in mensaje:
            return None
        raise


def _capas_tocadas(params, resultado):
    capas = []
    for clave in ("capa", "nombre_capa", "nombre"):
        if params.get(clave):
            capas.append(str(params[clave]))
    if isinstance(resultado, dict) and resultado.get("capa") and resultado["capa"] not in capas:
        capas.append(str(resultado["capa"]))
    return capas


def _preset_diseno(info, rol, workspace):
    archivo = (info or {}).get("archivo")
    if not archivo:
        return None
    ruta = Path(archivo)
    diseno = ruta.with_name(ruta.stem + ".design.md")
    if not diseno.is_file() or not dentro_del_workspace(diseno, workspace):
        return None
    try:
        datos = leer(diseno, workspace)
    except ErrorDiseno:
        return None
    return ((datos.get("efectivo") or {}).get("pinceles") or {}).get(rol, {}).get("preset")


def _anotar_diseno(info, metodo, params, resultado, respaldo, workspace):
    archivo = (info or {}).get("archivo")
    if not archivo:
        return resultado
    diseno = Path(archivo).with_name(Path(archivo).stem + ".design.md")
    if not diseno.is_file() or not dentro_del_workspace(diseno, workspace):
        return resultado
    try:
        registrar_accion(
            diseno,
            metodo,
            _capas_tocadas(params, resultado),
            str(respaldo) if respaldo else None,
            workspace=workspace,
        )
    except ErrorDiseno as exc:
        if isinstance(resultado, dict):
            resultado = dict(resultado)
            resultado["aviso_diseno"] = str(exc)
        return resultado
    if isinstance(resultado, dict):
        resultado = dict(resultado)
        resultado["design"] = str(diseno)
    return resultado


def ejecutar(metodo, params=None, *, escritura=None, cliente=None, workspace=None, momento=None):
    """Lanza un comando. Si escribe un .kra del workspace, primero lo respalda."""
    from krita_assistant_mcp.animar import exigir_puede_ejecutar

    exigir_puede_ejecutar(metodo=metodo)
    params = {clave: valor for clave, valor in dict(params or {}).items() if valor is not None}
    if escritura is None:
        escritura = requiere_respaldo(metodo, params)
    cliente = cliente or cliente_por_defecto()
    workspace = workspace or workspace_actual()
    necesita_documento = escritura or valida_referencias(metodo) or bool(params.get("rol"))
    info = _propiedades(cliente) if necesita_documento and metodo != "documento.propiedades" else None
    workspace = workspace_del_documento(workspace, info=info)
    respaldo = None
    if escritura:
        respaldo = respaldar_si_aplica(info, workspace, momento)
    if valida_referencias(metodo):
        validar_exportacion((info or {}).get("capas") or [])
    if params.get("rol") and not params.get("preset"):
        presets = (cliente.llamar("pincel.listar", {}) or {}).get("presets") or []
        params["preset"] = resolver_rol(params["rol"], presets, preset_pedido=_preset_diseno(info, params["rol"], workspace))
    if params.get("preset"):
        params.pop("rol", None)
    if metodo in EXPORTACIONES:
        defecto = "capas" if metodo == "capas.exportar" else "losetas"
        params["carpeta"] = str(
            resolver_carpeta_salida(params.get("carpeta"), workspace, info, defecto=defecto)
        )
    resultado = cliente.llamar(metodo, params)
    if escritura:
        if respaldo is not None and isinstance(resultado, dict):
            resultado = dict(resultado)
            resultado["respaldo"] = str(respaldo)
        resultado = _anotar_diseno(info, metodo, params, resultado, respaldo, workspace)
    return resultado
