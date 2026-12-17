"""Complemento de Krita. Registra la extensión solo dentro de Krita.

Así los módulos sin Qt (protocolo, validación, historial) se pueden importar
en las pruebas.
"""

try:
    import krita  # noqa: F401
except ImportError:
    krita = None

if krita is not None:
    from .extension import registrar

    registrar()
