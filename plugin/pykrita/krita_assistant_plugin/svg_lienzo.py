"""Ajuste de SVG al lienzo de Krita. Sin Qt.

Krita 5.3.5 interpreta las unidades SVG a 72 ppp. En un lienzo a 300 ppp
aplica `matrix(0.24)` (72/300) y una guía pensada en píxeles queda a
460,8 × 259,2 pt en un 1920×1080. El factor inverso (ppp/72) deja cada
coordenada en el píxel pedido.
"""

import re

_SVG_ABRE = re.compile(r"<svg\b([^>]*)>", re.I)
_SVG_CIERRA = re.compile(r"</svg\s*>", re.I)
_MARCA = re.compile(r'\bdata-krita-ppp\s*=\s*["\']', re.I)
_PPP_SVG = 72.0


def factor_ppp(ppp):
    try:
        valor = float(ppp)
    except (TypeError, ValueError):
        valor = _PPP_SVG
    if valor <= 0:
        valor = _PPP_SVG
    return valor / _PPP_SVG


def ajustar_svg_a_lienzo(svg, ancho, alto, ppp):
    """Devuelve el SVG con tamaño del lienzo y escala de píxeles."""
    texto = str(svg or "").strip()
    if not texto:
        return texto
    ancho = int(ancho)
    alto = int(alto)
    factor = factor_ppp(ppp)
    if _MARCA.search(texto):
        return texto
    if not _SVG_ABRE.search(texto):
        texto = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">%s</svg>'
            % (ancho, alto, ancho, alto, texto)
        )
    texto = _asegurar_tamano(texto, ancho, alto, ppp)
    if abs(factor - 1.0) < 1e-6:
        return texto
    return _envolver_escala(texto, factor)


def _asegurar_tamano(svg, ancho, alto, ppp):
    def reemplazo(match):
        attrs = match.group(1)
        attrs = _poner_attr(attrs, "width", str(ancho))
        attrs = _poner_attr(attrs, "height", str(alto))
        if not re.search(r"\bviewBox\s*=", attrs, re.I):
            attrs += ' viewBox="0 0 %d %d"' % (ancho, alto)
        attrs = _poner_attr(attrs, "data-krita-ppp", "%g" % float(ppp or _PPP_SVG))
        return "<svg%s>" % attrs

    return _SVG_ABRE.sub(reemplazo, svg, count=1)


def _poner_attr(attrs, nombre, valor):
    patron = re.compile(r'\b%s\s*=\s*("[^"]*"|\'[^\']*\')' % re.escape(nombre), re.I)
    pieza = ' %s="%s"' % (nombre, valor)
    if patron.search(attrs):
        return patron.sub(pieza, attrs, count=1)
    return attrs + pieza


def _envolver_escala(svg, factor):
    abre = _SVG_ABRE.search(svg)
    cierra = None
    for hallado in _SVG_CIERRA.finditer(svg):
        cierra = hallado
    if abre is None or cierra is None or cierra.start() < abre.end():
        return svg
    interior = svg[abre.end() : cierra.start()]
    grupo = '<g transform="scale(%s)">%s</g>' % (_formato_factor(factor), interior)
    return svg[: abre.end()] + grupo + svg[cierra.start() :]


def _formato_factor(factor):
    texto = "%.10f" % factor
    texto = texto.rstrip("0").rstrip(".")
    return texto or "1"
