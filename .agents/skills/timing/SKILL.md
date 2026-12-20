---
name: timing
description: Ajusta exposición y ritmo de la animación en Krita. Usar cuando el usuario pide /timing, $timing, en 1s o en 2s.
---

# /timing

Exposición, duración y espaciado. No redibuja las poses.

1. Llama a `etapa_ejecutar` con `comando` = `timing`.
2. Pasa `ritmo`, `pausas`, `aceleracion`, `frenado` o `fps` solo si el usuario o el diseño lo dicen.
3. `smears` solo si se pidieron. `borrar_claves` exige respaldo previo.
