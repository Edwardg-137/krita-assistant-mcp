"""Capas de referencia: ocultas, bloqueadas y fuera de la exportación."""

PREFIJO = "referencia:"
ETIQUETA = "referencia"


class ErrorReferencia(ValueError):
    def __init__(self, capas):
        self.capas = list(capas)
        super().__init__(
            "Hay capas de referencia o guía visibles o desbloqueadas: %s. "
            "Tienen que estar ocultas y bloqueadas antes de exportar." % ", ".join(self.capas)
        )


def _nombre(capa) -> str:
    return str(capa.get("nombre") or capa.get("name") or "").strip().lower()


def _etiqueta(capa) -> str:
    return str(capa.get("etiqueta") or capa.get("label") or "").strip().lower()


def es_referencia(capa) -> bool:
    if not isinstance(capa, dict):
        return False
    return _nombre(capa).startswith(PREFIJO) or _etiqueta(capa) == ETIQUETA


def es_guia(capa) -> bool:
    """Capa guía marcada: prefijo «guia:» o etiqueta guia. Un grupo llamado Guías no cuenta."""
    if not isinstance(capa, dict):
        return False
    if capa.get("guia") is True or capa.get("guía") is True:
        return True
    nombre = _nombre(capa)
    if nombre.startswith("guia:") or nombre.startswith("guía:"):
        return True
    return _etiqueta(capa) in {"guia", "guía", "guide"}


def excluida_del_render(capa) -> bool:
    """Referencias, guías y capas ocultas no entran en la exportación."""
    if not isinstance(capa, dict):
        return False
    if es_referencia(capa) or es_guia(capa):
        return True
    return not bool(capa.get("visible", True))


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
    """Falla si alguna capa de referencia o guía marcada está visible o desbloqueada."""
    malas = []

    def visitar(nodo):
        if es_referencia(nodo) or es_guia(nodo):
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


def clasificar_para_render(capas):
    """Nombres que se dibujan y nombres que se quedan fuera. No cambia la visibilidad."""
    incluidas = []
    excluidas = []

    def visitar(nodo):
        nombre = str(nodo.get("nombre") or nodo.get("name") or "").strip()
        if excluida_del_render(nodo):
            if nombre:
                excluidas.append(nombre)
        elif nodo.get("tipo") not in {"grouplayer", "grupo"} and nombre:
            incluidas.append(nombre)
        for hijo in _hijos(nodo):
            visitar(hijo)

    for capa in capas or []:
        if isinstance(capa, dict):
            visitar(capa)
    return incluidas, excluidas
