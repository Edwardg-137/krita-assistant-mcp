"""Contorno por máscara, sin Qt ni Krita."""

from krita_assistant_plugin.pixeles import alpha_mask, dilate, mask_and_not, tile_grid


def test_el_contorno_rodea_el_pixel_y_no_lo_pisa():
    ancho = alto = 5
    crudo = bytearray(ancho * alto * 4)
    centro = (2 * ancho + 2) * 4
    crudo[centro : centro + 4] = bytes((0, 0, 0, 255))
    solido = alpha_mask(bytes(crudo), 128)
    assert solido[2 * ancho + 2] == 255
    anillo = mask_and_not(dilate(solido, ancho, alto, 1, "round"), solido)
    assert anillo[2 * ancho + 2] == 0
    assert anillo.count(b"\xff") >= 4


def test_la_rejilla_de_losetas_no_se_sale_del_lienzo():
    assert tile_grid(64, 32, 32, 32) == [(0, 0, 0, 0), (32, 0, 0, 1)]
    assert tile_grid(10, 10, 32, 32) == []
