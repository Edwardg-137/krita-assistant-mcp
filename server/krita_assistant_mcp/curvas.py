"""Curvas suaves y perfil de presión. Sin Qt, para poder probarlo.

`curva: true` usa Catmull-Rom. También hay Chaikin y Bézier cúbico.
El taper deja la tinta fina en los extremos y llena en el centro,
como el lineart de Hades o Hollow Knight.
"""

import math


def _xy(punto):
    return float(punto[0]), float(punto[1])


def _presion(punto, defecto=1.0):
    if len(punto) < 3 or punto[2] is None:
        return defecto
    return max(0.0, min(1.0, float(punto[2])))


def _punto(x, y, presion):
    return [x, y, max(0.0, min(1.0, presion))]


def chaikin(puntos, iteraciones=2, cerrado=False):
    """Corta esquinas. Dos pasadas bastan para un contorno de piel o pelo."""
    actual = [list(punto) for punto in puntos]
    if len(actual) < 3:
        return actual
    veces = max(1, int(iteraciones))
    for _ in range(veces):
        siguiente = [] if cerrado else [actual[0]]
        ultimo = len(actual) if cerrado else len(actual) - 1
        for indice in range(ultimo):
            ax, ay = _xy(actual[indice])
            bx, by = _xy(actual[(indice + 1) % len(actual)])
            ap, bp = _presion(actual[indice]), _presion(actual[(indice + 1) % len(actual)])
            siguiente.append(_punto(0.75 * ax + 0.25 * bx, 0.75 * ay + 0.25 * by, 0.75 * ap + 0.25 * bp))
            siguiente.append(_punto(0.25 * ax + 0.75 * bx, 0.25 * ay + 0.75 * by, 0.25 * ap + 0.75 * bp))
        if not cerrado:
            siguiente.append(actual[-1])
        actual = siguiente
    return actual


def _catmull(p0, p1, p2, p3, t):
    t2 = t * t
    t3 = t2 * t
    return 0.5 * (
        (2 * p1)
        + (-p0 + p2) * t
        + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
        + (-p0 + 3 * p1 - 3 * p2 + p3) * t3
    )


def catmull_rom(puntos, muestras=8):
    """Curva que pasa por los puntos. `muestras` es cuántos pasos hay entre dos."""
    if len(puntos) < 3:
        return [list(punto) for punto in puntos]
    pasos = max(2, int(muestras))
    extendidos = [puntos[0], *puntos, puntos[-1]]
    salida = []
    for indice in range(1, len(extendidos) - 2):
        p0, p1, p2, p3 = (extendidos[indice + desplazamiento] for desplazamiento in (-1, 0, 1, 2))
        for paso in range(pasos):
            t = paso / pasos
            x = _catmull(_xy(p0)[0], _xy(p1)[0], _xy(p2)[0], _xy(p3)[0], t)
            y = _catmull(_xy(p0)[1], _xy(p1)[1], _xy(p2)[1], _xy(p3)[1], t)
            presion = _catmull(_presion(p0), _presion(p1), _presion(p2), _presion(p3), t)
            salida.append(_punto(x, y, presion))
    salida.append(_punto(*_xy(puntos[-1]), _presion(puntos[-1])))
    return salida


def _bezier(p0, p1, p2, p3, t):
    u = 1 - t
    return (u ** 3) * p0 + 3 * (u ** 2) * t * p1 + 3 * u * (t ** 2) * p2 + (t ** 3) * p3


def bezier(puntos, muestras=8):
    """Cúbicas entre puntos, con controles al estilo de un trazo continuo."""
    if len(puntos) < 3:
        return [list(punto) for punto in puntos]
    pasos = max(2, int(muestras))
    extendidos = [puntos[0], *puntos, puntos[-1]]
    salida = []
    for indice in range(1, len(extendidos) - 2):
        a, b, c, d = (extendidos[indice + desplazamiento] for desplazamiento in (-1, 0, 1, 2))
        ax, ay = _xy(a)
        bx, by = _xy(b)
        cx, cy = _xy(c)
        dx, dy = _xy(d)
        c1 = (bx + (cx - ax) / 6.0, by + (cy - ay) / 6.0)
        c2 = (cx - (dx - bx) / 6.0, cy - (dy - by) / 6.0)
        for paso in range(pasos):
            t = paso / pasos
            x = _bezier(bx, c1[0], c2[0], cx, t)
            y = _bezier(by, c1[1], c2[1], cy, t)
            presion = _bezier(_presion(b), _presion(b), _presion(c), _presion(c), t)
            salida.append(_punto(x, y, presion))
    salida.append(_punto(*_xy(puntos[-1]), _presion(puntos[-1])))
    return salida


def suavizar(puntos, curva=True, muestras=8, cerrado=False):
    if not curva or not puntos:
        return [list(punto) for punto in puntos]
    metodo = "catmull" if curva is True else str(curva).strip().lower()
    if metodo in {"1", "true", "si", "sí", "catmull", "catmull-rom", "catmullrom"}:
        return catmull_rom(puntos, muestras)
    if metodo in {"chaikin", "chaikin-corner"}:
        return chaikin(puntos, cerrado=cerrado)
    if metodo in {"bezier", "beziér", "cubica", "cúbica"}:
        return bezier(puntos, muestras)
    raise ValueError("Curva desconocida: %s. Usa catmull, chaikin o bezier." % curva)


def es_taper(presion):
    if isinstance(presion, dict):
        return str(presion.get("perfil") or presion.get("tipo") or "").lower() == "taper"
    texto = str(presion or "").strip().lower()
    return texto in {"taper", "ahusado", "entrada-salida"}


def aplicar_taper(puntos, entrada=0.18, salida=0.22, pico=1.0, minimo=0.05):
    """Presión que entra fina, sostiene el cuerpo y sale en punta."""
    cantidad = len(puntos)
    if cantidad == 0:
        return []
    if cantidad == 1:
        return [_punto(*_xy(puntos[0]), pico)]
    salida_pts = []
    for indice, punto in enumerate(puntos):
        t = indice / (cantidad - 1)
        if t < entrada:
            factor = t / entrada if entrada else 1
        elif t > 1 - salida:
            factor = (1 - t) / salida if salida else 1
        else:
            factor = 1
        factor = max(0.0, min(1.0, factor))
        presion = minimo + (pico - minimo) * factor
        salida_pts.append(_punto(*_xy(punto), presion))
    return salida_pts


def preparar_puntos(puntos, curva=None, presion=None, cerrado=False):
    """Suaviza y, si hace falta, aplica el perfil de presión."""
    if not isinstance(puntos, list) or len(puntos) < 2:
        raise ValueError("Hacen falta al menos dos puntos [x, y] o [x, y, presión].")
    limpios = []
    for punto in puntos:
        if not isinstance(punto, (list, tuple)) or len(punto) < 2:
            raise ValueError("Cada punto tiene que ser [x, y] o [x, y, presión].")
        x, y = float(punto[0]), float(punto[1])
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError("Un punto de la curva no es finito.")
        p = 1.0 if len(punto) < 3 or punto[2] is None else float(punto[2])
        limpios.append(_punto(x, y, p))
    if curva:
        limpios = suavizar(limpios, curva, cerrado=cerrado)
    if es_taper(presion):
        opciones = presion if isinstance(presion, dict) else {}
        limpios = aplicar_taper(
            limpios,
            entrada=float(opciones.get("entrada", 0.18)),
            salida=float(opciones.get("salida", 0.22)),
            pico=float(opciones.get("pico", 1.0)),
            minimo=float(opciones.get("minimo", 0.05)),
        )
    return limpios
