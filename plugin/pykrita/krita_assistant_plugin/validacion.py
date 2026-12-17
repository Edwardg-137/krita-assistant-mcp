"""Validación de argumentos del trazo y de la captura. Sin Qt."""

import math
import re

MAX_PUNTOS = 8000
_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_NOMBRE = re.compile(r"^[^\r\n\\/\x00]{1,80}$")


class TrazoInvalido(ValueError):
    """Los argumentos de krita_pintar_trazo no se pueden pintar."""


def _numero(valor, nombre, minimo, maximo):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise TrazoInvalido("%s debe ser un número." % nombre)
    numero = float(valor)
    if not math.isfinite(numero) or numero < minimo or numero > maximo:
        raise TrazoInvalido("%s debe estar entre %s y %s." % (nombre, minimo, maximo))
    return numero


def validar_trazo(datos: dict) -> dict:
    """Normaliza un trazo. Rechaza presión: paintPath deja un solo paso nativo."""
    if not isinstance(datos, dict):
        raise TrazoInvalido("Los argumentos del trazo deben ser un objeto.")
    puntos = datos.get("puntos")
    if not isinstance(puntos, list) or not 2 <= len(puntos) <= MAX_PUNTOS:
        raise TrazoInvalido("puntos debe ser una lista de 2 a %d coordenadas [x, y]." % MAX_PUNTOS)
    limpios = []
    for indice, punto in enumerate(puntos, start=1):
        if not isinstance(punto, (list, tuple)) or len(punto) != 2:
            raise TrazoInvalido(
                "El punto %d debe ser [x, y]. La presión no se acepta en este corte: "
                "paintPath deja un solo Ctrl+Z." % indice
            )
        try:
            x = float(punto[0])
            y = float(punto[1])
        except (TypeError, ValueError) as exc:
            raise TrazoInvalido("El punto %d no es numérico." % indice) from exc
        if isinstance(punto[0], bool) or isinstance(punto[1], bool):
            raise TrazoInvalido("El punto %d no es numérico." % indice)
        if not math.isfinite(x) or not math.isfinite(y):
            raise TrazoInvalido("El punto %d no es finito." % indice)
        if not -100000 <= x <= 100000 or not -100000 <= y <= 100000:
            raise TrazoInvalido("El punto %d queda fuera del rango permitido." % indice)
        limpios.append([x, y])

    nombre = datos.get("nombre_capa", "Boceto")
    if not isinstance(nombre, str) or not _NOMBRE.match(nombre.strip()):
        raise TrazoInvalido("nombre_capa debe tener de 1 a 80 caracteres y no puede incluir barras.")
    color = datos.get("color", "#1a1a1a")
    if not isinstance(color, str) or not _COLOR.match(color.strip()):
        raise TrazoInvalido("color debe ser #RGB o #RRGGBB.")
    preset = datos.get("preset")
    if preset is not None:
        if not isinstance(preset, str) or not preset.strip() or len(preset.strip()) > 120:
            raise TrazoInvalido("preset debe ser el nombre exacto de un pincel de Krita.")
        preset = preset.strip()
    incluir = datos.get("incluir_captura", True)
    if not isinstance(incluir, bool):
        raise TrazoInvalido("incluir_captura debe ser verdadero o falso.")
    return {
        "puntos": limpios,
        "nombre_capa": nombre.strip(),
        "color": color.strip(),
        "tamano": _numero(datos.get("tamano", 8), "tamano", 0.5, 1000),
        "opacidad": _numero(datos.get("opacidad", 1), "opacidad", 0, 1),
        "preset": preset,
        "incluir_captura": incluir,
    }


def validar_captura(origen: str = "documento", tamano_maximo: int = 1280) -> tuple[str, int]:
    if origen not in ("documento", "capa"):
        raise ValueError("origen debe ser «documento» o «capa».")
    if isinstance(tamano_maximo, bool) or not isinstance(tamano_maximo, int):
        raise ValueError("tamano_maximo debe ser un entero.")
    if not 64 <= tamano_maximo <= 2048:
        raise ValueError("tamano_maximo debe estar entre 64 y 2048.")
    return origen, tamano_maximo
