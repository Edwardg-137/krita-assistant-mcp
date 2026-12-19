"""Conteo de pasos del historial de Krita, sin Qt.

Adaptado de KritaPilot (MIT), copyright (c) 2026 KritaPilot contributors.
https://github.com/jowinjohnchemban/kritapilot
El texto de la licencia MIT está en LICENSE.
"""

COLA = 6


def hechos(estado):
    """Nombres de los pasos ya aplicados. estado es (indice, nombres) o None."""
    if estado is None:
        return None
    indice, nombres = estado
    if indice < 0:
        return []
    return list(nombres[: indice + 1])


def cola(estado, n=COLA):
    hechos_ahora = hechos(estado)
    if hechos_ahora is None:
        return None
    return hechos_ahora[-n:]


def pasos_registrados(antes, despues):
    """Cuántos pasos añadió Krita. Tolera que la pila descarte los más viejos."""
    previos, actuales = hechos(antes), hechos(despues)
    if previos is None or actuales is None:
        return 0
    if len(actuales) >= len(previos) and actuales[: len(previos)] == previos:
        return len(actuales) - len(previos)
    for descartados in range(1, len(previos)):
        if actuales[: len(previos) - descartados] == previos[descartados:]:
            return len(actuales) - (len(previos) - descartados)
    return 0


def puede_deshacer(cola_guardada, estado_actual, indice_guardado=None):
    """False si alguien editó el documento después y deshacer pisaría ese trabajo.

    El índice guardado manda: la ventana de nombres del docker se desplaza y
    dejaría un falso «el documento cambió» después de un deshacer correcto.
    """
    if estado_actual is None:
        return True
    if indice_guardado is not None and estado_actual[0] == indice_guardado:
        return True
    if cola_guardada is None:
        return True
    return cola(estado_actual) == list(cola_guardada)
