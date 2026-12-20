---
name: lineart
description: Traza la línea limpia con tinta en Krita. Usar cuando el usuario pide /lineart, $lineart o entintar.
---

# /lineart

Línea limpia con rol tinta y presión.

1. Llama a `etapa_ejecutar` con `comando` = `lineart`.
2. Pasa `puntos` con presión `[x, y, presión]`, o `trazos` para un lote.
3. `curva: true` suaviza. `presion: taper` entra y sale en punta.
4. Trazo uniforme: paintPath. Curvas editables: `svg`.
5. No apliques color ni borres las guías.
