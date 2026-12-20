---
name: color
description: Aplica colores base bajo el lineart en Krita. Usar cuando el usuario pide /color, $color o rellenar zonas.
---

# /color

Colores base en capas propias, debajo del lineart.

1. Llama a `etapa_ejecutar` con `comando` = `color`.
2. Pasa `color` (#RRGGBB), `zonas` o `trazos` con `tipo: poligono`.
3. No sombreades, no pongas textura y no pintes sobre Lineart.
