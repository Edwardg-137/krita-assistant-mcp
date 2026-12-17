"""Normaliza un PNG del lienzo a base64. Pillow rechaza bytes que no son una imagen."""

import base64
import io

from PIL import Image, UnidentifiedImageError

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MAX_BYTES = 24 * 1024 * 1024
MAX_LADO = 2048


def serializar_captura(png: bytes, *, origen: str, ancho_lienzo: int, alto_lienzo: int) -> dict:
    if origen not in ("documento", "capa"):
        raise ValueError("origen debe ser «documento» o «capa».")
    if not isinstance(png, (bytes, bytearray)) or not bytes(png).startswith(PNG_MAGIC):
        raise ValueError("La captura no es un PNG.")
    if len(png) > MAX_BYTES:
        raise ValueError("La captura supera el tamaño máximo.")
    try:
        with Image.open(io.BytesIO(png)) as imagen:
            imagen.load()
            if imagen.format != "PNG":
                raise ValueError("La captura no es un PNG.")
            if imagen.width < 1 or imagen.height < 1:
                raise ValueError("La captura está vacía.")
            if max(imagen.width, imagen.height) > MAX_LADO:
                imagen = imagen.copy()
                imagen.thumbnail((MAX_LADO, MAX_LADO))
            salida = io.BytesIO()
            imagen.save(salida, format="PNG")
            datos = salida.getvalue()
            ancho, alto = imagen.width, imagen.height
    except UnidentifiedImageError as exc:
        raise ValueError("No se pudo leer el PNG de la captura.") from exc
    return {
        "png_base64": base64.b64encode(datos).decode("ascii"),
        "mime": "image/png",
        "ancho": ancho,
        "alto": alto,
        "origen": origen,
        "lienzo": {"ancho": int(ancho_lienzo), "alto": int(alto_lienzo)},
    }
