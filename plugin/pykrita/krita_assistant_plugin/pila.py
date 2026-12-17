"""Pila en memoria de los pasos de IA de esta sesión de Krita."""

from .errores import ErrorPuente
from .historial import puede_deshacer, pasos_registrados, cola


class PilaIA:
    def __init__(self):
        self._ops = []

    def anotar(self, doc_id, antes, despues, descripcion):
        """Registra un paso de IA si Krita añadió historial nativo. Devuelve esos pasos."""
        pasos = pasos_registrados(antes, despues)
        if pasos <= 0:
            return 0
        self._ops.append(
            {
                "doc": doc_id,
                "pasos": pasos,
                "cola": cola(despues),
                "descripcion": descripcion,
            }
        )
        if len(self._ops) > 100:
            del self._ops[:-100]
        return pasos

    def tomar(self, doc_id, estado_actual):
        """Quita el último paso de este documento, o None si la pila está vacía.

        Si el historial nativo ya no coincide, lo deja en la pila y rechaza.
        """
        indice = None
        for i in range(len(self._ops) - 1, -1, -1):
            if self._ops[i]["doc"] == doc_id:
                indice = i
                break
        if indice is None:
            return None
        op = self._ops[indice]
        if not puede_deshacer(op["cola"], estado_actual):
            raise ErrorPuente(
                "El documento cambió en Krita después del último paso de la IA. "
                "No se deshace para no pisar ese trabajo."
            )
        del self._ops[indice]
        return op
