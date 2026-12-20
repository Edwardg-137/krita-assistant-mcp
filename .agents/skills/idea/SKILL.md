---
name: idea
description: Crea o actualiza el .design.md del trabajo en Krita. Usar cuando el usuario pide /idea, $idea o definir sujeto, estilo, paleta o master. No dibuja.
---

# /idea

Crea o actualiza `<trabajo>.design.md`. No dibuja.

1. Llama a `design_leer` si el archivo ya existe.
2. Llama a `etapa_ejecutar` con `comando` = `idea`.
3. Pasa solo lo que el usuario dijo: sujeto, estilo, proporciones, tipo, lienzo, master, decision.
4. `preparar_lienzo`, `grupos`, `ancho` y `alto` solo si pidió preparar el lienzo.
5. No pases puntos ni svg. No exportes. No borres `## Decisiones`.

Manda el prompt, luego el `.design.md`, luego el master, luego el defecto del servidor.
