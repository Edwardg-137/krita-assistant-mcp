---
name: huesos
description: Crea el esqueleto guía en Krita. Usar cuando el usuario pide /huesos, $huesos o un rig de pose.
---

# /huesos

Esqueleto guía. Vector SVG en dibujo estático; raster en animación.

1. Llama a `etapa_ejecutar` con `comando` = `huesos`.
2. En un personaje humano pasa `anatomia` (o el sujeto). El servidor arma el rig completo.
3. También puedes pasar `svg`. En animación pasa `puntos`.
4. No reutilices la capa Boceto. No dibujes anatomía final, ropa ni lineart.
5. Las coordenadas SVG van en píxeles del lienzo. El complemento corrige el factor 72/300 ppp de Krita 5.3.5.
