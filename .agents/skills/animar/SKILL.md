---
name: animar
description: Encadena etapas de animación en Krita con pausa de aprobación. Usar cuando el usuario pide /animar, $animar o el flujo completo.
---

# /animar

Encadena etapas y se detiene en cada una.

1. Llama a `animar_iniciar`. Sin lista: poses-clave, transicion, timing, limpieza. `completo: true` recorre dibujo y exportación.
2. El servidor deja `esperando_aprobacion` y un `approval_token` de un solo uso.
3. Espera la aprobación en el chat. Luego `animar_avanzar` con ese token.
4. Un token ausente, distinto o ya usado no avanza. `animar_estado` consulta. `animar_cancelar` cierra.
5. No llames a la etapa siguiente mientras espera.
