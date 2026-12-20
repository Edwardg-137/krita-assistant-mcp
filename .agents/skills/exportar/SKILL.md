---
name: exportar
description: Exporta el dibujo o la animación de Krita. Usar cuando el usuario pide /exportar, $exportar, PNG, spritesheet o video.
---

# /exportar

Exporta sin tocar el `.kra`.

1. Llama a `exportar_ejecutar`, no a `etapa_ejecutar`.
2. Si una capa `referencia:` o una guía está visible o desbloqueada, el servidor rechaza.
3. Animación por defecto: secuencia PNG, spritesheet y MP4. Dibujo: PNG.
4. `carpeta` relativa se resuelve junto al `.kra` o en la carpeta de trabajo. No pases rutas que Krita no pueda escribir.
