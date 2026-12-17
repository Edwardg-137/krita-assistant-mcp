"""Resolución exacta de roles de pincel para Krita 5.3. Sin Qt.

Los comandos piden un rol, nunca un fragmento. Un nombre parcial como
«Basic-5» coincide con varios presets del paquete base y no se usa para elegir.
"""

RESPALDO = "b)_Basic-1"

ROLES = {
    "boceto": ["c)_Pencil-2", "c)_Pencil-1_Hard", RESPALDO],
    "tinta": ["d)_Ink-3_Gpen", "d)_Ink-2_Fineliner", RESPALDO],
    "relleno": [RESPALDO],
    "sombra": ["b)_Airbrush_Soft", "b)_Basic-5_Size_Opacity", RESPALDO],
    "detalle": ["b)_Basic-5_Size_Opacity", RESPALDO],
    "borrador": ["a)_Eraser_Circle", "a)_Eraser_Soft", RESPALDO],
}


class PresetAmbiguo(ValueError):
    """Un fragmento coincide con más de un preset instalado."""

    def __init__(self, consulta, coincidencias):
        self.consulta = consulta
        self.coincidencias = list(coincidencias)
        super().__init__(
            "«%s» coincide con varios pinceles (%s). Hay que usar el nombre exacto."
            % (consulta, ", ".join(self.coincidencias))
        )


class PresetAusente(ValueError):
    """Ningún preset del rol está entre los instalados."""


def coincidencias_parciales(consulta, disponibles):
    """Nombres instalados que contienen `consulta`, sin elegir uno."""
    texto = str(consulta or "").strip().lower()
    if not texto:
        return []
    return [nombre for nombre in disponibles if texto in nombre.lower()]


def resolver_rol(rol, disponibles, preset_pedido=None):
    """Elige un preset por nombre exacto.

    Prioridad: el preset pedido (prompt o `.design.md`) si está instalado con
    ese nombre exacto; si no, la lista ordenada del rol; al final `b)_Basic-1`.
    Un pedido que no está instalado no se resuelve por coincidencia parcial:
    se sigue con la lista del rol.
    """
    if rol not in ROLES:
        raise ValueError("Rol de pincel desconocido: %s. Usa %s." % (rol, ", ".join(ROLES)))
    instalados = set(disponibles)
    pedido = str(preset_pedido).strip() if preset_pedido else ""
    if pedido and pedido in instalados:
        return pedido
    if pedido and rol is None:
        raise PresetAusente("No está instalado el pincel %r." % pedido)
    for nombre in ROLES[rol]:
        if nombre in instalados:
            return nombre
    if RESPALDO in instalados:
        return RESPALDO
    raise PresetAusente(
        "Ningún pincel del rol %s está instalado, ni el respaldo %s." % (rol, RESPALDO)
    )


def buscar_preset(consulta, disponibles):
    """Nombre exacto, o el único parcial. Varios parciales son un error."""
    texto = str(consulta or "").strip()
    if not texto:
        raise PresetAusente("Falta el nombre del pincel.")
    if texto in set(disponibles):
        return texto
    parciales = coincidencias_parciales(texto, disponibles)
    if len(parciales) == 1:
        return parciales[0]
    if len(parciales) > 1:
        raise PresetAmbiguo(texto, sorted(parciales))
    raise PresetAusente("No está instalado el pincel %r." % texto)
