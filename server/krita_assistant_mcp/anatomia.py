"""Rig anatómico y volúmenes para un personaje humano. Sin Qt.

`/huesos` tiene que leerse de un vistazo: línea de acción, canon en cabezas,
cráneo con ejes, columna en tres tramos, hombros y cadera en contrapposto,
caja torácica, pelvis, articulaciones y el eje del prop.
`/volumenes` construye encima cilindros con elipse, bloques y masas.
"""

import html

GRUPOS_HUESOS = (
    "accion",
    "canon",
    "craneo",
    "eje-facial",
    "cejas",
    "mandibula",
    "cervical",
    "dorsal",
    "lumbar",
    "hombros",
    "claviculas",
    "cadera",
    "contrapposto",
    "torax",
    "pelvis",
    "hombro-izq",
    "codo-izq",
    "muneca-izq",
    "mano-izq",
    "hombro-der",
    "codo-der",
    "muneca-der",
    "mano-der",
    "cadera-izq",
    "rodilla-izq",
    "tobillo-izq",
    "pie-izq",
    "cadera-der",
    "rodilla-der",
    "tobillo-der",
    "pie-der",
    "prop",
)

GRUPOS_VOLUMENES = (
    "cilindro-brazo-izq",
    "elipse-brazo-izq",
    "cilindro-brazo-der",
    "elipse-brazo-der",
    "cilindro-pierna-izq",
    "elipse-pierna-izq",
    "cilindro-pierna-der",
    "elipse-pierna-der",
    "bloque-torax",
    "bloque-pectoral",
    "bloque-deltoides",
    "bloque-pelvis",
    "masa-cabello",
    "masa-ropa",
)

_CLAVES_HUMANAS = ("humano", "humana", "personaje", "hombre", "mujer", "cazador", "anatom")


class ErrorAnatomia(ValueError):
    """El rig pedido no está completo."""


def parece_humano(*textos):
    junto = " ".join(str(texto or "") for texto in textos).lower()
    return any(clave in junto for clave in _CLAVES_HUMANAS)


def grupos_de(svg):
    import re

    return set(re.findall(r'\bid="([^"]+)"', svg or ""))


def validar_huesos(svg):
    faltan = [grupo for grupo in GRUPOS_HUESOS if grupo not in grupos_de(svg)]
    if faltan:
        raise ErrorAnatomia(
            "El rig de /huesos está incompleto. Faltan: %s." % ", ".join(faltan)
        )
    return True


def validar_volumenes(svg):
    faltan = [grupo for grupo in GRUPOS_VOLUMENES if grupo not in grupos_de(svg)]
    if faltan:
        raise ErrorAnatomia(
            "Los volúmenes están incompletos. Faltan: %s." % ", ".join(faltan)
        )
    return True


def _num(pose, clave, defecto):
    valor = (pose or {}).get(clave, defecto)
    return float(valor)


def _par(valor, defecto):
    if isinstance(valor, (list, tuple)) and len(valor) >= 2:
        return float(valor[0]), float(valor[1])
    return defecto


def construir_pose(pose=None, ancho=1920, alto=1080):
    """Figura de pie en contrapposto. Las claves del dict pisan el canon."""
    pose = dict(pose or {})
    cabezas = _num(pose, "cabezas", 7.2)
    suelo = _num(pose, "suelo", alto * 0.92)
    origen = _par(pose.get("origen"), (ancho * 0.38, alto * 0.12))
    alto_cabeza = _num(pose, "alto_cabeza", max(24.0, (suelo - origen[1]) / cabezas))
    peso = str(pose.get("peso") or "der").lower()
    signo = 1 if peso.startswith("d") else -1
    ox, oy = origen

    def y_cabezas(cantidad):
        return oy + alto_cabeza * cantidad

    craneo = (ox, oy + alto_cabeza * 0.45)
    menton = (ox + signo * alto_cabeza * 0.04, y_cabezas(1.0))
    cervical = (ox + signo * alto_cabeza * 0.06, y_cabezas(1.25))
    hombros_y = y_cabezas(1.55)
    dorsal = (ox + signo * alto_cabeza * 0.02, y_cabezas(2.4))
    lumbar = (ox - signo * alto_cabeza * 0.08, y_cabezas(3.35))
    pelvis_c = (ox - signo * alto_cabeza * 0.1, y_cabezas(3.9))
    ancho_hombro = alto_cabeza * 0.95
    ancho_cadera = alto_cabeza * 0.55
    hombro_izq = (ox - ancho_hombro, hombros_y)
    hombro_der = (ox + ancho_hombro, hombros_y + signo * alto_cabeza * 0.06)
    cadera_izq = (pelvis_c[0] - ancho_cadera, pelvis_c[1])
    cadera_der = (pelvis_c[0] + ancho_cadera, pelvis_c[1] + signo * alto_cabeza * 0.08)
    puntos = {
        "craneo": craneo,
        "menton": menton,
        "cervical": cervical,
        "dorsal": dorsal,
        "lumbar": lumbar,
        "pelvis": pelvis_c,
        "hombro-izq": hombro_izq,
        "codo-izq": (hombro_izq[0] - alto_cabeza * 0.15, y_cabezas(2.7)),
        "muneca-izq": (hombro_izq[0] - alto_cabeza * 0.05, y_cabezas(3.7)),
        "mano-izq": (hombro_izq[0], y_cabezas(4.15)),
        "hombro-der": hombro_der,
        "codo-der": (hombro_der[0] + alto_cabeza * 0.2, y_cabezas(2.55)),
        "muneca-der": (hombro_der[0] - alto_cabeza * 0.05, y_cabezas(3.45)),
        "mano-der": (hombro_der[0] - alto_cabeza * 0.15, y_cabezas(3.9)),
        "cadera-izq": cadera_izq,
        "rodilla-izq": (cadera_izq[0] - signo * alto_cabeza * 0.08, y_cabezas(5.45)),
        "tobillo-izq": (cadera_izq[0], y_cabezas(6.85)),
        "pie-izq": (cadera_izq[0] + alto_cabeza * 0.35, suelo),
        "cadera-der": cadera_der,
        "rodilla-der": (cadera_der[0] + signo * alto_cabeza * 0.05, y_cabezas(5.4)),
        "tobillo-der": (cadera_der[0], y_cabezas(6.9)),
        "pie-der": (cadera_der[0] + alto_cabeza * 0.4, suelo),
    }
    explicitos = pose.get("articulaciones") or {}
    for clave, valor in explicitos.items():
        if isinstance(valor, (list, tuple)) and len(valor) >= 2:
            puntos[str(clave)] = (float(valor[0]), float(valor[1]))
    prop = pose.get("prop") or [
        (puntos["mano-der"][0] + alto_cabeza * 0.4, puntos["mano-der"][1]),
        (puntos["mano-der"][0] + alto_cabeza * 0.7, suelo),
    ]
    return {
        "cabezas": cabezas,
        "alto_cabeza": alto_cabeza,
        "origen": origen,
        "suelo": suelo,
        "peso": "der" if signo > 0 else "izq",
        "puntos": puntos,
        "prop": [(float(p[0]), float(p[1])) for p in prop],
        "rx": alto_cabeza * 0.38,
        "ry": alto_cabeza * 0.48,
    }


def _linea(a, b, color, grosor=3):
    return '<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="%s" stroke-width="%g" fill="none"/>' % (
        a[0], a[1], b[0], b[1], color, grosor,
    )


def _circulo(centro, radio, color):
    return '<circle cx="%g" cy="%g" r="%g" fill="none" stroke="%s" stroke-width="2"/>' % (
        centro[0], centro[1], radio, color,
    )


def _grupo(identificador, contenido):
    return '<g id="%s">%s</g>' % (html.escape(identificador, quote=True), contenido)


def svg_huesos(pose=None, ancho=1920, alto=1080):
    """SVG editable con todos los grupos del rig humano."""
    figura = construir_pose(pose, ancho, alto)
    p = figura["puntos"]
    h = figura["alto_cabeza"]
    azul = "#2F6FED"
    grupos = [
        _grupo("accion", _linea(p["craneo"], p["pelvis"], "#E24B4B", 4)),
        _grupo(
            "canon",
            "".join(
                _linea((figura["origen"][0] - h * 1.4, figura["origen"][1] + h * i),
                       (figura["origen"][0] - h * 1.1, figura["origen"][1] + h * i), "#888", 1)
                for i in range(int(figura["cabezas"]) + 1)
            ),
        ),
        _grupo("craneo", '<ellipse cx="%g" cy="%g" rx="%g" ry="%g" fill="none" stroke="%s" stroke-width="2"/>' % (
            p["craneo"][0], p["craneo"][1], figura["rx"], figura["ry"], azul)),
        _grupo("eje-facial", _linea((p["craneo"][0], p["craneo"][1] - figura["ry"]), p["menton"], azul, 1.5)),
        _grupo("cejas", _linea(
            (p["craneo"][0] - figura["rx"] * 0.7, p["craneo"][1] - figura["ry"] * 0.15),
            (p["craneo"][0] + figura["rx"] * 0.55, p["craneo"][1] - figura["ry"] * 0.28),
            azul, 2)),
        _grupo("mandibula", _linea(
            (p["craneo"][0] - figura["rx"] * 0.8, p["craneo"][1] + figura["ry"] * 0.35),
            p["menton"], azul, 2)),
        _grupo("cervical", _linea(p["menton"], p["cervical"], azul, 3)),
        _grupo("dorsal", _linea(p["cervical"], p["dorsal"], azul, 3)),
        _grupo("lumbar", _linea(p["dorsal"], p["lumbar"], azul, 3) + _linea(p["lumbar"], p["pelvis"], azul, 3)),
        _grupo("hombros", _linea(p["hombro-izq"], p["hombro-der"], azul, 3)),
        _grupo("claviculas", _linea(p["hombro-izq"], p["cervical"], azul, 2) + _linea(p["cervical"], p["hombro-der"], azul, 2)),
        _grupo("cadera", _linea(p["cadera-izq"], p["cadera-der"], azul, 3)),
        _grupo("contrapposto", _linea(p["hombro-izq"], p["cadera-der"], "#C47B2B", 1.5) + _linea(p["hombro-der"], p["cadera-izq"], "#C47B2B", 1.5)),
        _grupo("torax", '<rect x="%g" y="%g" width="%g" height="%g" fill="none" stroke="%s" stroke-width="2"/>' % (
            p["hombro-izq"][0] + h * 0.15, p["cervical"][1], (p["hombro-der"][0] - p["hombro-izq"][0]) * 0.7, h * 1.3, azul)),
        _grupo("pelvis", '<rect x="%g" y="%g" width="%g" height="%g" fill="none" stroke="%s" stroke-width="2"/>' % (
            p["cadera-izq"][0], p["lumbar"][1], p["cadera-der"][0] - p["cadera-izq"][0], h * 0.7, azul)),
    ]
    for lado in ("izq", "der"):
        for articulacion, radio in (("hombro", 7), ("codo", 6), ("muneca", 5), ("mano", 8),
                                    ("cadera", 7), ("rodilla", 6), ("tobillo", 5), ("pie", 4)):
            clave = "%s-%s" % (articulacion, lado)
            grupos.append(_grupo(clave, _circulo(p[clave], radio, azul)))
        grupos.append(_grupo("brazo-linea-" + lado, _linea(p["hombro-" + lado], p["codo-" + lado], azul, 2)
                             + _linea(p["codo-" + lado], p["muneca-" + lado], azul, 2)
                             + _linea(p["muneca-" + lado], p["mano-" + lado], azul, 2)))
        grupos.append(_grupo("pierna-linea-" + lado, _linea(p["cadera-" + lado], p["rodilla-" + lado], azul, 2)
                             + _linea(p["rodilla-" + lado], p["tobillo-" + lado], azul, 2)
                             + _linea(p["tobillo-" + lado], p["pie-" + lado], azul, 2)))
    prop = figura["prop"]
    grupos.append(_grupo("prop", _linea(prop[0], prop[1], "#5C6B73", 3)))
    cuerpo = "".join(grupos)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" anatomia="humano" width="%g" height="%g" viewBox="0 0 %g %g">%s</svg>'
        % (ancho, alto, ancho, alto, cuerpo)
    )


def _elipse(cx, cy, rx, ry, color):
    return '<ellipse cx="%g" cy="%g" rx="%g" ry="%g" fill="none" stroke="%s" stroke-width="2"/>' % (
        cx, cy, rx, ry, color,
    )


def svg_volumenes(pose=None, ancho=1920, alto=1080):
    """Cilindros con elipse de perspectiva, bloques y masas de pelo y ropa."""
    figura = construir_pose(pose, ancho, alto)
    p = figura["puntos"]
    h = figura["alto_cabeza"]
    naranja = "#E07A3D"
    grupos = []

    def cilindro(nombre, a, b, radio):
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        return _grupo("cilindro-" + nombre, _linea(a, b, naranja, radio * 0.35)) + _grupo(
            "elipse-" + nombre, _elipse(mx, my, radio, radio * 0.35, naranja)
        )

    grupos.append(cilindro("brazo-izq", p["hombro-izq"], p["muneca-izq"], h * 0.22))
    grupos.append(cilindro("brazo-der", p["hombro-der"], p["muneca-der"], h * 0.22))
    grupos.append(cilindro("pierna-izq", p["cadera-izq"], p["tobillo-izq"], h * 0.28))
    grupos.append(cilindro("pierna-der", p["cadera-der"], p["tobillo-der"], h * 0.28))
    grupos.append(_grupo("bloque-torax", '<rect x="%g" y="%g" width="%g" height="%g" fill="none" stroke="%s" stroke-width="2"/>' % (
        p["hombro-izq"][0] + h * 0.2, p["cervical"][1], h * 1.5, h * 1.35, naranja)))
    grupos.append(_grupo("bloque-pectoral", '<rect x="%g" y="%g" width="%g" height="%g" fill="none" stroke="%s" stroke-width="2"/>' % (
        p["hombro-izq"][0] + h * 0.35, p["cervical"][1] + h * 0.25, h * 1.2, h * 0.7, naranja)))
    grupos.append(_grupo("bloque-deltoides", _circulo(p["hombro-izq"], h * 0.28, naranja) + _circulo(p["hombro-der"], h * 0.28, naranja)))
    grupos.append(_grupo("bloque-pelvis", '<rect x="%g" y="%g" width="%g" height="%g" fill="none" stroke="%s" stroke-width="2"/>' % (
        p["cadera-izq"][0] - h * 0.05, p["lumbar"][1], (p["cadera-der"][0] - p["cadera-izq"][0]) + h * 0.1, h * 0.8, naranja)))
    grupos.append(_grupo("masa-cabello", _elipse(p["craneo"][0], p["craneo"][1] - h * 0.05, figura["rx"] * 1.25, figura["ry"] * 1.35, naranja)))
    grupos.append(_grupo("masa-ropa", '<path d="M %g %g L %g %g L %g %g L %g %g Z" fill="none" stroke="%s" stroke-width="2"/>' % (
        p["cadera-izq"][0] - h * 0.1, p["pelvis"][1],
        p["cadera-der"][0] + h * 0.15, p["pelvis"][1],
        p["cadera-der"][0] + h * 0.45, p["rodilla-der"][1],
        p["cadera-izq"][0] - h * 0.2, p["rodilla-izq"][1],
        naranja,
    )))
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" anatomia="humano" width="%g" height="%g" viewBox="0 0 %g %g">%s</svg>'
        % (ancho, alto, ancho, alto, "".join(grupos))
    )
