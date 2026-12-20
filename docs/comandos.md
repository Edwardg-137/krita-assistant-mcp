# Los 15 comandos

Cada comando es un prompt MCP. El nombre en Cursor es `/idea`, `/boceto`, y así con los quince. En Codex CLI el mismo flujo es una Agent Skill (`$idea`, `$boceto`). El prompt o la skill inyectan las reglas de la etapa. Quien ejecuta el cambio en Krita es una herramienta del servidor, no el texto solo.

Reglas comunes:

1. Antes de actuar se lee `<trabajo>.design.md` y, si está enlazado, el `master-<nombre>.design.md`.
2. Antes de modificar un `.kra` ya guardado en la carpeta de trabajo, se copia a `.krita-backups/`.
3. Se toma una captura antes y otra después, salvo en las etapas que no tocan el lienzo.
4. Ningún comando hace el trabajo de otra etapa ni borra `## Decisiones`.
5. Al terminar, `## Registro` anota el comando, las capas y el respaldo.
6. Ningún comando genera imágenes.
7. El tipo de capa, la presión, el pincel, los fps, la duración y el ritmo salen del prompt o del `.design.md`. Si nadie los fijó, el servidor no inventa un número.

La precedencia es: instrucción del prompt, luego el archivo del trabajo, luego el master, luego el valor por defecto de esta página.

## Dibujo

| Comando | Qué hace | Capa por defecto | Trazo por defecto | Nunca |
| :--- | :--- | :--- | :--- | :--- |
| `/idea` | Crea o actualiza el `.design.md` y enlaza o crea el master si hace falta. Prepara lienzo y grupos solo si el prompt lo pide. | Ninguna | No dibuja | Dibujar, exportar o pisar decisiones ya escritas. |
| `/boceto` | Miniaturas, línea de acción y masas. | Raster (`paintlayer`) | `paintPath` | Entintar, colorear o tocar lineart o color. |
| `/huesos` | Esqueleto guía de la pose o la acción. | Vector SVG en dibujo; raster en animación | Formas SVG, o `paintPath` si la capa es raster | Anatomía final, ropa, lineart, o pintar encima del boceto. |
| `/volumenes` | Cajas, cilindros y peso sobre los huesos. | Vector SVG en dibujo; raster en animación | Formas SVG, o `paintPath` si la capa es raster | Pasar a lineart, aplicar color o borrar la capa de huesos. |
| `/lineart` | Línea limpia siguiendo boceto o volúmenes, con el rol `tinta`. | Raster. Vector solo si el prompt pide curvas editables | `paintLine` con presión. `paintPath` si el prompt pide un trazo uniforme | Color, sombras o borrar las guías. |
| `/color` | Colores base en capas separadas, debajo del lineart. | Raster, una capa o grupo por zona | Relleno, rol `relleno` | Sombras, textura o pintar sobre el lineart. |
| `/sombras` | Luces y sombras en una capa propia, recortada o con modo de fusión. | Raster | `paintLine` suave, o `paintPath` si el estilo es cel. Rol `sombra` | Cambiar los colores base o el lineart. |
| `/detalles` | Textura, reflejos y bordes. | Raster | `paintLine` con presión, rol `detalle` | Cambiar composición, pose o anatomía. |

### Vector en las guías, raster en todo lo demás

`/huesos` y `/volumenes` usan una capa vectorial SVG cuando el trabajo es un dibujo estático, para que las guías sigan siendo curvas editables. En animación pasan a raster (`paintlayer`).

Krita solo guarda fotogramas clave de dibujo en capas raster. Por eso `/poses-clave`, `/transicion`, `/timing` y `/limpieza` trabajan siempre sobre `paintlayer`, aunque el prompt nombre una capa vectorial: el servidor rechaza el vector en esas cuatro etapas.

El resto de los comandos de dibujo (`/boceto`, `/lineart`, `/color`, `/sombras`, `/detalles`) son raster. `/lineart` pasa a SVG solo si el prompt pide curvas editables. Cualquier defecto se cambia diciéndolo en el prompt o en `## Etapas` del `.design.md`.

## Animación

| Comando | Qué hace | Capa y trazo | Nunca |
| :--- | :--- | :--- | :--- |
| `/poses-clave` | Extremos y breakdowns en la línea de tiempo, y papel cebolla. | Raster animada, `paintPath` | Rellenar intermedios, tinta final o exportar. |
| `/transicion` | Dibuja los intermedios, o prepara esqueletos, papel cebolla y hueco en la línea de tiempo si el prompt dice «preparar». | Raster animada, `paintPath` (o `paintLine` si se pide presión) | Alterar una pose clave aprobada sin pedirlo. |
| `/timing` | Exposición, duración y espaciado: en 1s, en 2s, pausas, aceleración, frenado, fps. | La capa raster que ya existe. Sin trazo nuevo, salvo smears pedidos | Redibujar poses o borrar fotogramas clave sin respaldo. |
| `/limpieza` | Tinta de cada fotograma en una capa nueva, coherente con el `.design.md`. | Raster animada nueva, `paintLine`, rol `tinta` | Borrar el boceto o las poses clave. |
| `/exportar` | Comprueba referencias y guías, y exporta. No modifica el contenido del `.kra`. | Solo lectura | Sacar capas de referencia o guías, pisar el `.kra` o encender capas ocultas. |

Los fps, la duración y el ritmo salen del prompt o del `.design.md`. Si nadie los escribió, el servidor no pone 24 fps ni otro defecto.

### Presión y Ctrl+Z

`paintPath` (el defecto de `/boceto`, `/poses-clave` y `/transicion`) deja el trazo en un solo paso del historial de Krita. Un `Ctrl+Z` lo quita. `krita_deshacer` revierte ese paso y, si la llamada creó la capa, también la quita.

`paintLine` (el defecto de `/lineart`, `/sombras`, `/detalles` y `/limpieza`) pinta con presión variable. Krita puede anotar varios pasos nativos. El servidor los cuenta y `krita_deshacer` los revierte todos de una vez, con la pila del complemento. Si después de ese paso alguien dibujó a mano, `krita_deshacer` se niega.

Para forzar el otro trazo, dilo en el prompt (`trazo uniforme` pide `paintPath`; `con presión` pide `paintLine`) o escríbelo en `## Etapas`.

### Pausa de `/animar`

El prompt, por sí solo, es texto: un modelo podría seguir de largo. La pausa la impone el servidor.

1. `animar_iniciar` abre una sesión con la lista pedida. Sin lista, el flujo es `/poses-clave`, `/transicion`, `/timing` y `/limpieza`.
2. Al terminar cada etapa el estado queda en `esperando_aprobacion`. La respuesta trae un `approval_token` de un solo uso, la captura y el resumen.
3. `animar_avanzar` solo continúa si recibe ese token. Un token ausente, distinto o ya usado no avanza. Mientras se espera, el servidor rechaza la etapa siguiente y las herramientas con las que esa etapa escribiría.
4. `animar_estado` consulta la sesión. `animar_cancelar` la cierra.

La aprobación se escribe en el chat. Quien llama a `animar_avanzar` es el modelo, después de leer esa aprobación, y solo con el token vigente.

La batería de inspección (`krita-assistant-probar`) presenta ella misma el token entre etapas, porque no hay un chat. Eso no apaga la pausa del servidor: sin el token, la sesión no avanza. En Cursor la confirmación sigue siendo tuya.

### Exportación por defecto

`/exportar` mira antes el árbol de capas. Si una capa `referencia:` o una guía marcada (`guia:` o etiqueta `guia`) está visible o desbloqueada, no exporta. Esas capas, y las ocultas, no entran en el render y el servidor no las enciende. No sobrescribe el `.kra`.

Si el prompt no pide otro formato:

- **Animación:** secuencia PNG, spritesheet (Pillow, con un JSON de ancho, alto, columnas, filas, fps y número de fotogramas) y video MP4. El video usa el `ffmpeg.exe` de Krita 5.2+ o `ffmpeg` del PATH. WebM o GIF solo si el prompt los nombra.
- **Dibujo estático:** PNG a la resolución del lienzo. JPG u otro formato solo si el prompt lo pide.

El rango de fotogramas y el nombre de salida también salen del prompt.

## Revisión

| Comando | Qué hace | Nunca |
| :--- | :--- | :--- |
| `/revisar` | Captura el lienzo o las capas pedidas y deja el `.design.md` a la vista para contrastar anatomía, silueta, arcos o consistencia. | Dibujar, mover capas, cambiar fotogramas, editar el `.kra` o crear un respaldo. |

`/revisar` rechaza puntos, SVG, color y cualquier otro argumento de pintura.
