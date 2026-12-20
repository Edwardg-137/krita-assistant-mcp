---
name: boceto
description: Dibuja masas y línea de acción en Krita. Usar cuando el usuario pide /boceto, $boceto o un boceto de masas.
---

# /boceto

Masas y línea de acción en una capa raster `Boceto`. Un solo Ctrl+Z.

1. Lee el diseño con `design_leer` si hace falta.
2. Llama a `etapa_ejecutar` con `comando` = `boceto` y `puntos`.
3. Trazo por defecto: paintPath. No entintes, no colorees, no toques lineart ni color.
4. No llames aparte a `krita_pintar_trazo`: duplicaría el respaldo.
