"""Carpeta de trabajo del IDE o CLI. No hay una raíz fija."""

from pathlib import Path


def workspace_actual() -> Path:
    return Path.cwd()


def dentro_del_workspace(ruta: Path, workspace: Path | None = None) -> bool:
    base = (workspace or workspace_actual()).resolve()
    try:
        ruta.resolve().relative_to(base)
    except (ValueError, OSError):
        return False
    return True


def workspace_del_documento(workspace: Path | None = None, ruta=None, info=None) -> Path:
    """Carpeta del .design.md o del .kra cuando el cwd del servidor es otro sitio."""
    base = (workspace or workspace_actual()).resolve()
    if ruta:
        candidato = Path(ruta)
        if candidato.is_absolute() and not dentro_del_workspace(candidato, base):
            return candidato.resolve().parent
    archivo = (info or {}).get("archivo") if isinstance(info, dict) else None
    if archivo:
        kra = Path(archivo)
        if kra.is_absolute() and kra.suffix.lower() == ".kra" and not dentro_del_workspace(kra, base):
            return kra.resolve().parent
    return base


def resolver_en_workspace(ruta, workspace: Path | None = None) -> Path:
    """Ruta absoluta dentro del workspace. Rechaza las que se salen."""
    base = (workspace or workspace_actual()).resolve()
    candidato = Path(ruta)
    if not candidato.is_absolute():
        candidato = base / candidato
    candidato = candidato.resolve()
    if not dentro_del_workspace(candidato, base):
        raise ValueError("La ruta tiene que estar dentro de la carpeta de trabajo.")
    return candidato


def resolver_carpeta_salida(carpeta, workspace=None, info=None, defecto="exportaciones") -> Path:
    """Carpeta de exportación. Lo relativo cae junto al .kra, o en el workspace."""
    base = workspace_del_documento(workspace, info=info)
    texto = str(carpeta or defecto).strip() or defecto
    candidato = Path(texto)
    if not candidato.is_absolute():
        archivo = (info or {}).get("archivo") if isinstance(info, dict) else None
        if archivo:
            candidato = Path(archivo).resolve().parent / candidato
        else:
            candidato = base / candidato
    candidato = candidato.resolve()
    if dentro_del_workspace(candidato, base):
        return candidato
    archivo = (info or {}).get("archivo") if isinstance(info, dict) else None
    if archivo:
        try:
            candidato.relative_to(Path(archivo).resolve().parent)
            return candidato
        except (ValueError, OSError):
            pass
    raise ValueError("La ruta tiene que estar dentro de la carpeta de trabajo.")
