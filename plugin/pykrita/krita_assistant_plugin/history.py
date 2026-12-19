"""Pila de historial de los comandos de IA.

Adaptado de KritaPilot (MIT), copyright (c) 2026 KritaPilot contributors.
https://github.com/jowinjohnchemban/kritapilot
El texto de la licencia MIT está en LICENSE.

Cada comando anota cuántos pasos nativos añadió Krita. `paintLine` con
presión genera un paso por tramo; `krita_deshacer` los revierte todos de un
golpe, sin dejar a medias el trazo de la IA.
"""

from .pila import PilaIA

PILA = PilaIA()


def registrar(doc_id, antes, despues, comando, pasos_emitidos=None):
    """Anota el comando si Krita sumó historial nativo. Devuelve esos pasos."""
    pasos = PILA.anotar(doc_id, antes, despues, comando, pasos_emitidos=pasos_emitidos)
    return {"comando": comando, "pasos_nativos": pasos, "descripcion": comando}


def pendiente(doc_id, estado_actual):
    """Quita de la pila el último comando de este documento, o None si no hay."""
    return PILA.tomar(doc_id, estado_actual)
