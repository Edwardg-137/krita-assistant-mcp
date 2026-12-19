"""Resolución de roles de pincel para Krita 5.3. Sin Qt.

Los comandos piden un rol, nunca un fragmento. Un nombre parcial como
«Basic-5» coincide con varios presets del paquete base y no se usa para elegir.

Krita 5.3.5 nombra los presets con espacios (`c) Pencil-2`). Versiones
anteriores del paquete usaban guion bajo (`c)_Pencil-2`). La resolución
acepta las dos formas y devuelve el nombre que está instalado.
"""

import unicodedata

RESPALDO = "b)_Basic-1"

ROLES = {
    "boceto": ["c)_Pencil-2", "c)_Pencil-1_Hard", RESPALDO],
    "tinta": ["d)_Ink-3_Gpen", "d)_Ink-2_Fineliner", RESPALDO],
    "relleno": [RESPALDO],
    "sombra": ["b)_Airbrush_Soft", "b)_Basic-5_Size_Opacity", RESPALDO],
    "detalle": ["b)_Basic-5_Size_Opacity", RESPALDO],
    "borrador": ["a)_Eraser_Circle", "a)_Eraser_Soft", RESPALDO],
}

# Nombres que pide el prompt. Apuntan al rol canónico de ROLES.
ALIAS = {
    "boceto": "boceto",
    "lineart": "tinta",
    "linea": "tinta",
    "tinta": "tinta",
    "color": "relleno",
    "relleno": "relleno",
    "base": "relleno",
    "sombra": "sombra",
    "sombras": "sombra",
    "luz": "sombra",
    "luces": "sombra",
    "detalle": "detalle",
    "detalles": "detalle",
    "borrador": "borrador",
    "goma": "borrador",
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


def _sin_acentos(texto):
    descompuesto = unicodedata.normalize("NFD", str(texto))
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def clave_preset(nombre):
    """Espacios y guiones bajos cuentan igual. No distingue mayúsculas."""
    texto = _sin_acentos(nombre).replace("_", " ")
    return " ".join(texto.split()).casefold()


def rol_canonico(rol):
    texto = _sin_acentos(str(rol or "")).strip().casefold()
    texto = " ".join(texto.split())
    if texto in ALIAS:
        return ALIAS[texto]
    if texto in ROLES:
        return texto
    raise ValueError("Rol de pincel desconocido: %s. Usa %s." % (rol, ", ".join(ROLES)))


def indice_instalados(disponibles):
    """Mapa de clave normalizada al nombre real, en el orden de Krita."""
    instalados = []
    por_clave = {}
    for nombre in disponibles or []:
        if nombre is None:
            continue
        texto = str(nombre)
        instalados.append(texto)
        por_clave.setdefault(clave_preset(texto), texto)
    return instalados, por_clave


def nombre_instalado(consulta, disponibles):
    """El nombre vivo en Krita, o None si esa forma no está instalada."""
    if not consulta:
        return None
    instalados, por_clave = indice_instalados(disponibles)
    texto = str(consulta).strip()
    if texto in instalados:
        return texto
    return por_clave.get(clave_preset(texto))


def coincidencias_parciales(consulta, disponibles):
    """Nombres instalados que contienen `consulta`, sin elegir uno."""
    texto = clave_preset(consulta)
    if not texto:
        return []
    return [nombre for nombre in (disponibles or []) if texto in clave_preset(nombre)]


def resolver_rol(rol, disponibles, preset_pedido=None):
    """Elige un preset por nombre, tolerando espacios y guiones bajos.

    Prioridad: el preset pedido (prompt o `.design.md`) si está instalado;
    si no, la lista ordenada del rol; al final `b)_Basic-1` en cualquiera
    de sus formas. Un pedido que no está instalado no se resuelve por
    coincidencia parcial: se sigue con la lista del rol.
    """
    canon = rol_canonico(rol)
    instalados, por_clave = indice_instalados(disponibles)
    pedido = str(preset_pedido).strip() if preset_pedido else ""
    if pedido:
        vivo = nombre_instalado(pedido, instalados)
        if vivo:
            return vivo
    for nombre in ROLES[canon]:
        vivo = por_clave.get(clave_preset(nombre))
        if vivo:
            return vivo
    respaldo = por_clave.get(clave_preset(RESPALDO))
    if respaldo:
        return respaldo
    raise PresetAusente(
        "Ningún pincel del rol %s está instalado, ni el respaldo %s." % (canon, RESPALDO)
    )


def buscar_preset(consulta, disponibles):
    """Nombre instalado, o el único parcial. Varios parciales son un error."""
    texto = str(consulta or "").strip()
    if not texto:
        raise PresetAusente("Falta el nombre del pincel.")
    vivo = nombre_instalado(texto, disponibles)
    if vivo:
        return vivo
    parciales = coincidencias_parciales(texto, disponibles)
    if len(parciales) == 1:
        return parciales[0]
    if len(parciales) > 1:
        raise PresetAmbiguo(texto, sorted(parciales))
    raise PresetAusente("No está instalado el pincel %r." % texto)
