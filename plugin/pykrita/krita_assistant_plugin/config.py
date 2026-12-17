"""Host, puerto y token del puente. Sin Qt, para usarlo también desde el servidor."""

import os
import secrets
from pathlib import Path

VARIABLE_HOST = "KRITA_MCP_HOST"
VARIABLE_PUERTO = "KRITA_MCP_PORT"
VARIABLE_TOKEN = "KRITA_MCP_TOKEN"
VARIABLE_HOME = "KRITA_MCP_HOME"

HOST_POR_DEFECTO = "127.0.0.1"
PUERTO_POR_DEFECTO = 47321
TOKEN_MINIMO = 16


def directorio_datos() -> Path:
    """Carpeta del token: KRITA_MCP_HOME, si no %LOCALAPPDATA%\\krita-assistant-mcp."""
    explicito = os.environ.get(VARIABLE_HOME, "").strip()
    if explicito:
        return Path(explicito).expanduser()
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "krita-assistant-mcp"


def ruta_token() -> Path:
    return directorio_datos() / "token"


def host_resuelto() -> str:
    """Solo loopback. Una dirección distinta se rechaza."""
    host = os.environ.get(VARIABLE_HOST, "").strip() or HOST_POR_DEFECTO
    if host == "localhost":
        return HOST_POR_DEFECTO
    if host != HOST_POR_DEFECTO:
        raise ValueError("KRITA_MCP_HOST solo puede ser 127.0.0.1.")
    return host


def puerto_resuelto() -> int:
    crudo = os.environ.get(VARIABLE_PUERTO, "").strip()
    if not crudo:
        return PUERTO_POR_DEFECTO
    try:
        puerto = int(crudo)
    except ValueError as exc:
        raise ValueError("KRITA_MCP_PORT debe ser un entero.") from exc
    if not 1 <= puerto <= 65535:
        raise ValueError("KRITA_MCP_PORT debe estar entre 1 y 65535.")
    return puerto


def cargar_token(crear: bool = False) -> str:
    """Token de KRITA_MCP_TOKEN o del archivo local. No lo imprime."""
    entorno = os.environ.get(VARIABLE_TOKEN, "").strip()
    if entorno:
        if len(entorno) < TOKEN_MINIMO:
            raise ValueError("KRITA_MCP_TOKEN debe tener al menos %d caracteres." % TOKEN_MINIMO)
        return entorno
    ruta = ruta_token()
    if ruta.is_file():
        guardado = ruta.read_text(encoding="utf-8").strip()
        if len(guardado) >= TOKEN_MINIMO:
            return guardado
    if not crear:
        raise ValueError(
            "No hay token. Abre Krita con el complemento Asistente de Krita "
            "(crea %s) o define KRITA_MCP_TOKEN." % ruta
        )
    ruta.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    ruta.write_text(token, encoding="utf-8")
    try:
        os.chmod(ruta, 0o600)
    except OSError:
        pass
    return token
