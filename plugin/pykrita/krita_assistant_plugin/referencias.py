"""Capas de referencia: ocultas, bloqueadas y fuera de la exportación."""

PREFIJO = "referencia:"
ETIQUETA = "referencia"


class ErrorReferencia(ValueError):
    def __init__(self, capas):
        self.capas = list(capas)
        super().__init__(
            "Hay capas de referencia visibles o desbloqueadas: %s. "
            "Tienen que estar ocultas y bloqueadas antes de exportar." % ", ".join(self.capas)
        )


def es_referencia(capa) -> bool:
    if not isinstance(capa, dict):
        return False
    nombre = str(capa.get("nombre") or capa.get("name") or "").strip().lower()
    etiqueta = str(capa.get("etiqueta") or capa.get("label") or "").strip().lower()
    return nombre.startswith(PREFIJO) or etiqueta == ETIQUETA


def nombre_referencia(nombre: str) -> str:
    texto = " ".join(str(nombre or "").strip().split())
    if not texto:
        raise ValueError("La capa de referencia necesita un nombre.")
    if texto.lower().startswith(PREFIJO):
        resto = texto[len(PREFIJO) :].strip()
        if not resto:
            raise ValueError("La capa de referencia necesita un nombre detrás del prefijo.")
        return PREFIJO + " " + resto
    return PREFIJO + " " + texto


def preparar(nombre: str) -> dict:
    """Estado con el que se crea o se marca una capa de referencia."""
    return {
        "nombre": nombre_referencia(nombre),
        "locked": True,
        "visible": False,
        "etiqueta": ETIQUETA,
    }


def _hijos(capa):
    return capa.get("hijos") or capa.get("children") or []


def validar_exportacion(capas) -> bool:
    """Falla si alguna capa de referencia está visible o desbloqueada."""
    malas = []

    def visitar(nodo):
        if es_referencia(nodo):
            visible = bool(nodo.get("visible", True))
            bloqueada = nodo.get("locked", nodo.get("bloqueada"))
            if visible or not bloqueada:
                malas.append(str(nodo.get("nombre") or nodo.get("name") or "sin nombre"))
        for hijo in _hijos(nodo):
            visitar(hijo)

    for capa in capas or []:
        visitar(capa)
    if malas:
        raise ErrorReferencia(malas)
    return True
