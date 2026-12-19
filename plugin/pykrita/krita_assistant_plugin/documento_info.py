"""Datos de tiempo del documento, sin Qt, para poder probarlos."""


def datos_tiempo(doc):
    """fps y rango de la línea de tiempo. None si esta build no los expone."""
    fps = doc.framesPerSecond() if hasattr(doc, "framesPerSecond") else None
    inicio = doc.fullClipRangeStartTime() if hasattr(doc, "fullClipRangeStartTime") else None
    fin = doc.fullClipRangeEndTime() if hasattr(doc, "fullClipRangeEndTime") else None
    return {"fps": fps, "inicio": inicio, "fin": fin}
