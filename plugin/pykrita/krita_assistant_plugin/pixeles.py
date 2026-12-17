"""Operaciones de píxel sobre buffers BGRA de 8 bits, sin Qt.

Adaptado de KritaPilot (MIT), copyright (c) 2026 KritaPilot contributors.
https://github.com/jowinjohnchemban/kritapilot
El texto de la licencia MIT está en LICENSE.

Krita no trae numpy. Las máscaras se mueven con enteros y `bytes.translate`.
"""

import array
import sys

from .errores import ErrorPuente

MAX_PALETTE = 256
INVERT = bytes(255 - v for v in range(256))
BAYER4 = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)


def alpha_mask(raw, threshold=128):
    umbral = max(1, min(255, int(threshold)))
    return raw[3::4].translate(bytes(255 if valor >= umbral else 0 for valor in range(256)))


def invert_mask(mask):
    return mask.translate(INVERT)


def dilate(mask, w, h, radius, shape="round"):
    """Engorda una máscara. `round` alterna vecindad para acercarse a un círculo."""
    n = w * h
    if radius <= 0 or n == 0:
        return bytes(mask)
    full = (1 << (8 * n)) - 1
    not_first = int.from_bytes((b"\x00" + b"\xff" * (w - 1)) * h, "little")
    not_last = int.from_bytes((b"\xff" * (w - 1) + b"\x00") * h, "little")
    bits = int.from_bytes(bytes(mask), "little")
    row = 8 * w
    for paso in range(int(radius)):
        cuadrado = shape == "square" or (shape == "round" and paso % 2 == 1)
        across = bits | ((bits >> 8) & not_last) | ((bits << 8) & not_first & full)
        if cuadrado:
            bits = across | (across >> row) | ((across << row) & full)
        else:
            bits = across | (bits >> row) | ((bits << row) & full)
    return bits.to_bytes(n, "little")


def erode(mask, w, h, radius, shape="round"):
    return invert_mask(dilate(invert_mask(mask), w, h, radius, shape))


def mask_and_not(incluida, excluida):
    n = len(incluida)
    return (
        int.from_bytes(bytes(incluida), "little")
        & ~int.from_bytes(bytes(excluida), "little")
        & ((1 << (8 * n)) - 1)
    ).to_bytes(n, "little")


def paint_mask(mask, rgba):
    """BGRA: el color donde la máscara está encendida y transparente en el resto."""
    rojo, verde, azul, alfa = rgba
    salida = bytearray(len(mask) * 4)
    for offset, valor in ((0, azul), (1, verde), (2, rojo), (3, alfa)):
        salida[offset::4] = bytes(mask).translate(bytes(valor if bit else 0 for bit in range(256)))
    return bytes(salida)


def _pixels(raw):
    datos = array.array("I")
    datos.frombytes(bytes(raw[: len(raw) // 4 * 4]))
    if datos.itemsize != 4:
        raise ErrorPuente("Esta plataforma no empaqueta el píxel en 4 bytes.")
    if sys.byteorder != "little":
        datos.byteswap()
    return datos


def _rgb(valor):
    return (valor >> 16) & 255, (valor >> 8) & 255, valor & 255


def median_cut(raw, colors, min_alpha=128, sample=200000):
    pixeles = _pixels(raw)
    paso = max(1, len(pixeles) // sample)
    cuentas = {}
    for valor in pixeles[::paso]:
        if (valor >> 24) >= min_alpha:
            clave = valor & 0xFFFFFF
            cuentas[clave] = cuentas.get(clave, 0) + 1
    if not cuentas:
        return []
    cajas = [list(cuentas.items())]
    colores = max(1, min(MAX_PALETTE, int(colors)))
    while len(cajas) < colores:
        mejor, eje, extension = None, 0, -1
        for indice, caja in enumerate(cajas):
            if len(caja) < 2:
                continue
            for shift in (16, 8, 0):
                valores = [(clave >> shift) & 255 for clave, _cuenta in caja]
                ancho = max(valores) - min(valores)
                if ancho > extension:
                    mejor, eje, extension = indice, shift, ancho
        if mejor is None or extension <= 0:
            break
        caja = sorted(cajas.pop(mejor), key=lambda par: (par[0] >> eje) & 255)
        total, acumulado, corte = sum(cuenta for _clave, cuenta in caja), 0, 1
        for indice, (_clave, cuenta) in enumerate(caja):
            acumulado += cuenta
            if acumulado * 2 >= total:
                corte = max(1, min(len(caja) - 1, indice + 1))
                break
        cajas += [caja[:corte], caja[corte:]]
    salida = []
    for caja in cajas:
        total = float(sum(cuenta for _clave, cuenta in caja))
        salida.append(
            tuple(int(round(sum(((clave >> shift) & 255) * cuenta for clave, cuenta in caja) / total)) for shift in (16, 8, 0))
        )
    return sorted(set(salida), key=lambda color: 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2])


def _nearest(paleta):
    cache = {}

    def buscar(rojo, verde, azul):
        clave = ((rojo >> 2) << 12) | ((verde >> 2) << 6) | (azul >> 2)
        elegido = cache.get(clave)
        if elegido is None:
            elegido = min(
                paleta,
                key=lambda color: 2 * (color[0] - rojo) ** 2 + 4 * (color[1] - verde) ** 2 + 3 * (color[2] - azul) ** 2,
            )
            cache[clave] = elegido
        return elegido

    return buscar


def quantize(raw, w, h, palette, dither="none", strength=48, alpha_threshold=None):
    if not palette:
        raise ErrorPuente("La paleta está vacía.")
    buscar = _nearest([tuple(int(canal) for canal in color[:3]) for color in palette])
    pixeles = _pixels(raw)
    salida = bytearray(len(pixeles) * 4)
    umbral = None if alpha_threshold is None else max(1, min(255, int(alpha_threshold)))

    def alfa(valor):
        return valor if umbral is None else (255 if valor >= umbral else 0)

    if dither == "floyd":
        error = [[0.0, 0.0, 0.0] for _ in range(w + 2)]
        for y in range(h):
            siguiente = [[0.0, 0.0, 0.0] for _ in range(w + 2)]
            for x in range(w):
                indice = y * w + x
                valor = pixeles[indice]
                a = alfa(valor >> 24)
                if a == 0:
                    continue
                actual = error[x + 1]
                rojo = min(255, max(0, int(((valor >> 16) & 255) + actual[0] + 0.5)))
                verde = min(255, max(0, int(((valor >> 8) & 255) + actual[1] + 0.5)))
                azul = min(255, max(0, int((valor & 255) + actual[2] + 0.5)))
                color = buscar(rojo, verde, azul)
                offset = indice * 4
                salida[offset], salida[offset + 1], salida[offset + 2], salida[offset + 3] = color[2], color[1], color[0], a
                for canal, delta in enumerate((rojo - color[0], verde - color[1], azul - color[2])):
                    if delta:
                        error[x + 2][canal] += delta * 7 / 16
                        siguiente[x][canal] += delta * 3 / 16
                        siguiente[x + 1][canal] += delta * 5 / 16
                        siguiente[x + 2][canal] += delta / 16
            error = siguiente
        return bytes(salida)

    ordenado = dither == "ordered"
    fuerza = float(strength)
    for y in range(h):
        fila = BAYER4[(y % 4) * 4 : (y % 4) * 4 + 4]
        for x in range(w):
            indice = y * w + x
            valor = pixeles[indice]
            a = alfa(valor >> 24)
            if a == 0:
                continue
            rojo, verde, azul = (valor >> 16) & 255, (valor >> 8) & 255, valor & 255
            if ordenado:
                delta = int((fila[x % 4] / 16.0 - 0.5) * fuerza)
                rojo, verde, azul = min(255, max(0, rojo + delta)), min(255, max(0, verde + delta)), min(255, max(0, azul + delta))
            color = buscar(rojo, verde, azul)
            offset = indice * 4
            salida[offset], salida[offset + 1], salida[offset + 2], salida[offset + 3] = color[2], color[1], color[0], a
    return bytes(salida)


def swap_colors(raw, pairs, tolerance=0):
    pixeles = _pixels(raw)
    tolerancia = max(0, min(255, int(tolerance)))
    memoria = {}
    cambiados = 0
    salida = bytearray(raw)
    for indice, valor in enumerate(pixeles):
        if (valor >> 24) == 0:
            continue
        elegido = memoria.get(valor, False)
        if elegido is False:
            elegido = None
            rojo, verde, azul = _rgb(valor)
            for origen, destino in pairs:
                if abs(rojo - origen[0]) <= tolerancia and abs(verde - origen[1]) <= tolerancia and abs(azul - origen[2]) <= tolerancia:
                    elegido = destino
                    break
            memoria[valor] = elegido
        if elegido is not None:
            offset = indice * 4
            salida[offset], salida[offset + 1], salida[offset + 2] = elegido[2], elegido[1], elegido[0]
            if len(elegido) > 3 and elegido[3] < 255:
                salida[offset + 3] = min(valor >> 24, elegido[3])
            cambiados += 1
    return bytes(salida), cambiados


def used_colors(raw, limit=MAX_PALETTE + 1, min_alpha=1):
    vistos = set()
    for valor in _pixels(raw):
        if (valor >> 24) >= min_alpha:
            vistos.add(valor & 0xFFFFFF)
            if len(vistos) >= limit:
                break
    return [_rgb(clave) for clave in vistos]


def tile_grid(width, height, tile_w, tile_h, margin=0, spacing=0):
    if tile_w <= 0 or tile_h <= 0:
        raise ErrorPuente("La loseta necesita ancho y alto.")
    salida = []
    y, fila = margin, 0
    while y + tile_h <= height - margin:
        x, columna = margin, 0
        while x + tile_w <= width - margin:
            salida.append((x, y, fila, columna))
            x += tile_w + spacing
            columna += 1
        y += tile_h + spacing
        fila += 1
    return salida
