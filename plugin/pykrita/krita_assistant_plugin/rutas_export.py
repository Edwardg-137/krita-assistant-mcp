"""Carpetas de exportación del complemento. Sin Qt.

Una ruta relativa se resuelve contra la carpeta del documento abierto.
Si el .kra aún no está guardado, contra el directorio actual del proceso.
Así `capas` no intenta escribir en el cwd de Krita (a menudo System32).
"""

from pathlib import Path


def carpeta_exportacion(carpeta, archivo_documento=None, defecto="capas", cwd=None):
    texto = str(carpeta or defecto).strip() or defecto
    destino = Path(texto)
    if destino.is_absolute():
        return destino
    if archivo_documento:
        base = Path(archivo_documento).resolve().parent
    else:
        base = Path(cwd) if cwd is not None else Path.cwd()
    return (base / destino).resolve()
