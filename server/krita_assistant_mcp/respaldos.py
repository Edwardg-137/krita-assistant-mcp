"""Copias de un .kra antes de modificarlo. Van a `.krita-backups/`."""

import shutil
from datetime import datetime
from pathlib import Path

from krita_assistant_mcp.rutas import dentro_del_workspace, workspace_actual

CARPETA = ".krita-backups"


class ErrorRespaldo(RuntimeError):
    """No se pudo copiar el .kra. El comando de escritura no debe seguir."""


def _momento(momento):
    return momento or datetime.now()


def nombre_respaldo(origen: Path, momento=None) -> str:
    cuando = _momento(momento)
    return "%s_%s%s" % (origen.stem, cuando.strftime("%Y-%m-%d_%H-%M-%S"), origen.suffix.lower() or ".kra")


def carpeta_respaldos(workspace: Path | None = None) -> Path:
    return (workspace or workspace_actual()).resolve() / CARPETA


def es_kra_del_workspace(origen, workspace: Path | None = None) -> bool:
    """Un .kra que ya existe dentro de la carpeta de trabajo, fuera de la propia carpeta de respaldos."""
    if not origen:
        return False
    ruta = Path(origen)
    if ruta.suffix.lower() != ".kra" or not ruta.is_file():
        return False
    base = (workspace or workspace_actual()).resolve()
    if not dentro_del_workspace(ruta, base):
        return False
    try:
        ruta.resolve().relative_to(carpeta_respaldos(base))
    except ValueError:
        return True
    return False


def respaldar_archivo(origen, workspace: Path | None = None, momento=None) -> Path:
    """Copia `origen` a `.krita-backups/<nombre>_YYYY-MM-DD_HH-MM-SS.kra`."""
    ruta = Path(origen)
    base = (workspace or workspace_actual()).resolve()
    if not es_kra_del_workspace(ruta, base):
        raise ErrorRespaldo("Solo se respalda un .kra que ya existe en la carpeta de trabajo.")
    destino_dir = carpeta_respaldos(base)
    try:
        destino_dir.mkdir(parents=True, exist_ok=True)
        destino = destino_dir / nombre_respaldo(ruta, momento)
        indice = 2
        while destino.exists():
            destino = destino_dir / (
                "%s_%s-%d%s" % (ruta.stem, _momento(momento).strftime("%Y-%m-%d_%H-%M-%S"), indice, ruta.suffix.lower())
            )
            indice += 1
        shutil.copy2(ruta, destino)
    except OSError as exc:
        raise ErrorRespaldo("No se pudo guardar el respaldo de %s (%s)." % (ruta.name, exc)) from exc
    if not destino.is_file() or destino.stat().st_size != ruta.stat().st_size:
        raise ErrorRespaldo("El respaldo de %s quedó incompleto." % ruta.name)
    return destino


def respaldar_si_aplica(info: dict | None, workspace: Path | None = None, momento=None):
    """Copia el .kra abierto si vive en el workspace. None si no hay archivo que copiar."""
    if not info:
        return None
    archivo = info.get("archivo") or info.get("file")
    if not es_kra_del_workspace(archivo, workspace):
        return None
    return respaldar_archivo(archivo, workspace, momento)
