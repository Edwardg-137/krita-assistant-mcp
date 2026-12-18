# krita-assistant-mcp

Servidor MCP libre (MIT) que conecta Cursor (Grok Build) con Krita 5.3+ para asistir el dibujo y la animación cuadro a cuadro. La IA propone trazos y capas editables dentro de Krita. El artista revisa, corrige o deshace cada paso.

Esta entrega es la **Etapa 4**: los 15 comandos de la v1. Suma la animación (`poses-clave`, `transicion`, `timing`, `limpieza`), la pausa de `/animar` en el servidor y `/exportar`.

## Qué es

- Un servidor MCP en Python que habla por `stdio` con el IDE.
- Un complemento de Krita que ejecuta las operaciones sobre el documento abierto: documento, capas, pinceles, trazos, selección, filtros, SVG y línea de tiempo.
- Trazos hechos con el motor de pinceles de Krita. `paintPath` deja el trazo en un solo paso de historial; `paintLine` lleva presión y se deshace de un golpe.

## Qué no es

- No genera imágenes ni incluye proveedores de IA generativa.
- No ejecuta código arbitrario dentro de Krita: no hay `eval` ni una consola remota.
- No corre un modelo propio: usa el modelo del cliente MCP.
- No pisa trabajo a mano. Si el documento cambió en Krita después del último paso de la IA, `krita_deshacer` se niega.

## Arquitectura

```mermaid
flowchart LR
    Cursor["Cursor / Grok Build"] -- "MCP stdio" --> Servidor["Servidor Python"]
    Servidor -- "127.0.0.1 + token" --> Plugin["Complemento de Krita"]
    Plugin --> Documento["Documento abierto"]
```

El complemento escucha solo en `127.0.0.1`. Cada petición lleva un token secreto (`KRITA_MCP_TOKEN` o un archivo en el perfil del usuario). El socket encola el trabajo y un temporizador lo ejecuta en el hilo de la interfaz de Krita.

## Herramientas de esta etapa

| Herramienta | Qué hace |
| :--- | :--- |
| `krita_ping` | Comprueba la conexión, la versión de Krita y el documento activo. |
| `krita_capturar_lienzo` | Devuelve el documento o la capa activa en PNG para que el modelo vea el lienzo. |
| `krita_pintar_trazo` | Crea o selecciona una capa raster, apaga *Instant Preview* un momento, espera a que el lienzo quede libre y pinta con `paintPath`. |
| `krita_deshacer` | Deshace el último paso de IA con la pila del complemento, que a su vez usa el historial nativo de Krita. |

El prompt MCP `boceto` (en Cursor, `/boceto`) pide capturar el lienzo, pintar un boceto en una capa nueva y volver a capturar.

## Instalación en Windows 11

Hace falta Python 3.10 o posterior **del sistema** para el servidor. Krita usa su propio Python para el complemento; no instales el SDK de MCP dentro de Krita.

```powershell
git clone https://github.com/Edwardg-137/krita-assistant-mcp.git
cd krita-assistant-mcp
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Copia el contenido de `plugin\pykrita\` a `%APPDATA%\krita\pykrita\`:

- `krita_assistant_plugin.desktop`
- la carpeta `krita_assistant_plugin\`

En Krita 5.3.4: **Configuración → Configurar Krita → Gestor de complementos de Python**, activa **Asistente de Krita** y reinicia Krita. Abre o crea un documento. La barra de estado debe decir que el puente escucha en `127.0.0.1:47321`.

En Cursor (Grok Build), añade el servidor en `%USERPROFILE%\.cursor\mcp.json` (o en la configuración MCP). La guía paso a paso está en [`docs/instalacion.md`](docs/instalacion.md).

```json
{
  "mcpServers": {
    "krita-assistant": {
      "command": "C:\\ruta\\krita-assistant-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "krita_assistant_mcp"]
    }
  }
}
```

Abre Krita antes que Cursor la primera vez: el complemento crea el token en `%LOCALAPPDATA%\krita-assistant-mcp\token` y el servidor lo lee de ahí. Si defines `KRITA_MCP_TOKEN`, tiene que verlo tanto Krita (variable de usuario de Windows) como el bloque `env` de `mcp.json`.

| Variable | Defecto | Uso |
| :--- | :--- | :--- |
| `KRITA_MCP_HOST` | `127.0.0.1` | Solo loopback. Cualquier otra dirección se rechaza. |
| `KRITA_MCP_PORT` | `47321` | El mismo valor en Krita y en el servidor. |
| `KRITA_MCP_TOKEN` | archivo local | Secreto compartido, mínimo 16 caracteres. |

## Probar el corte

Con Krita abierto en un documento y el servidor conectado en Cursor:

1. Pide `krita_ping` y comprueba la versión (5.3.x) y el nombre del documento.
2. Pide `krita_capturar_lienzo` y confirma que el modelo recibe el PNG.
3. Pide un trazo, por ejemplo de `(100, 100)` a `(400, 300)` en la capa `Boceto`. Debe verse en Krita y `Ctrl+Z` deshace el trazo.
4. Pide `krita_deshacer` para revertir el último paso de IA (si esa llamada creó la capa, también la quita).
5. Invoca el prompt `/boceto` y anota cómo lo muestra Cursor.

Las pruebas automáticas no abren Krita:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Etapa 2

Además del corte de la etapa 1, el servidor cubre el control del documento, las capas, los pinceles, los trazos, la selección, los filtros, el SVG, la línea de tiempo y el acabado (59 operaciones). No hay generación de imágenes.

- `trazo.linea` y `trazo.tinta` pintan con `paintLine` y presión. Apagan *Instant Preview*, esperan a que el lienzo quede libre y anotan cuántos pasos nativos creó Krita. `krita_deshacer` los revierte todos de un golpe.
- Antes de un comando que modifica un `.kra` ya guardado en la carpeta de trabajo, el servidor copia el archivo a `.krita-backups/<nombre>_YYYY-MM-DD_HH-MM-SS.kra`. `krita_respaldar` hace esa copia a mano.
- `<trabajo>.design.md` se lee, se crea y se actualiza sin borrar `## Decisiones` ni el texto editado a mano. Si `## Trabajo` enlaza `master-<nombre>.design.md`, esas reglas se heredan. Manda el prompt, luego el archivo del trabajo, luego el master y al final el valor por defecto. `design_leer`, `design_crear_o_actualizar` y `design_registrar_accion` exponen ese archivo.
- Los roles `boceto`, `tinta`, `relleno`, `sombra`, `detalle` y `borrador` se resuelven por nombre exacto contra los presets instalados. Si el `.design.md` nombra un preset que existe, ese gana. Si no, se usa la lista del rol y, al final, `b)_Basic-1`.
- `krita_capa_referencia` crea o marca una capa `referencia:` bloqueada y oculta. Exportar capas o cortar una hoja falla si alguna capa de referencia está visible o desbloqueada.

## Etapa 3

Nueve prompts MCP: `idea`, `boceto`, `huesos`, `volumenes`, `lineart`, `color`, `sombras`, `detalles` y `revisar`. En Cursor se invocan como `/idea`, `/boceto` y el resto igual.

La ficha de cada etapa (capa en dibujo y en animación, trazo, rol, si es solo lectura y lo que no debe hacer) vive en un solo sitio para que `/animar` y la batería de pruebas la reutilicen. Manda el prompt, luego `## Etapas` y `## Pinceles` de `<trabajo>.design.md`, luego el master y al final el valor por defecto.

| Comando | Capa por defecto | Trazo por defecto | Rol |
| :--- | :--- | :--- | :--- |
| `idea` | Ninguna | No dibuja | — |
| `boceto` | Raster | `paintPath` (un Ctrl+Z) | boceto |
| `huesos` | Vector SVG en dibujo; raster en animación | Formas SVG, o `paintPath` en raster | boceto |
| `volumenes` | Vector SVG en dibujo; raster en animación | Formas SVG, o `paintPath` en raster | boceto |
| `lineart` | Raster (vector si el prompt pide curvas) | `paintLine` con presión | tinta |
| `color` | Raster, debajo del lineart | Relleno | relleno |
| `sombras` | Raster recortada, debajo del lineart | `paintLine` suave, o `paintPath` si el estilo es cel | sombra |
| `detalles` | Raster | `paintLine` con presión | detalle |
| `revisar` | Ninguna | Solo lectura | — |

`etapa_ejecutar` es la herramienta de esos comandos. En los de escritura el ciclo es fijo: leer el master y el `.design.md`, copiar el `.kra` a `.krita-backups/`, capturar, pintar con el pincel del rol, volver a capturar y anotar `## Registro`. `idea` solo prepara el lienzo o los grupos si el prompt lo pide, y no pisa `## Decisiones`. `revisar` captura y devuelve el diseño para contrastarlo; no dibuja, no mueve capas, no toca el `.kra` y no crea un respaldo.

`etapa_resolver` muestra la ficha ya resuelta, sin llamar a Krita. Las capas `referencia:` siguen bloqueadas, ocultas y fuera de estos comandos. Ningún comando genera imágenes.

## Etapa 4

Seis prompts nuevos. Con los nueve de la etapa 3 quedan los quince de la v1.

| Comando | Qué hace | Defecto |
| :--- | :--- | :--- |
| `poses-clave` | Extremos y breakdowns en una capa raster animada, y papel cebolla. | `paintPath`. No rellena intermedios ni exporta. |
| `transicion` | Dibuja los intermedios o prepara esqueletos, papel cebolla y espacio en la línea de tiempo. | `paintPath`. No toca las poses clave aprobadas. |
| `timing` | Exposición, duración y espaciado (en 1s, en 2s, pausas, aceleración, frenado, fps). | Sin trazo nuevo. Los smears solo si se piden. |
| `limpieza` | Tinta de cada fotograma en una capa raster animada nueva. | `paintLine` con presión y rol `tinta`. No borra el boceto ni las poses. |
| `animar` | Encadena las etapas pedidas, o el flujo de animación. | Pausa en el servidor entre etapas. |
| `exportar` | Secuencia, spritesheet y video, o PNG si el dibujo es estático. | Rechaza referencias y guías visibles o desbloqueadas. |

En Krita la línea de tiempo solo admite fotogramas clave de dibujo en capas raster. Esos cuatro comandos trabajan sobre `paintlayer`. El fps, la duración y el ritmo salen del prompt o del `.design.md`. Si nadie los fijó, el servidor no inventa un valor.

`/animar` no se queda en el texto del prompt. `animar_iniciar` corre la primera etapa y deja la sesión en `esperando_aprobacion`, con un `approval_token` de un solo uso, la captura y el resumen. Hasta que `animar_avanzar` reciba ese token, el servidor rechaza la etapa siguiente y las herramientas con las que esa etapa escribiría. Un token ausente, inválido o ya usado no avanza. `animar_estado` consulta la sesión y `animar_cancelar` la cierra. Sin lista de etapas, el flujo es `poses-clave`, `transicion`, `timing` y `limpieza`.

`exportar_ejecutar` comprueba antes de renderizar que toda capa `referencia:` y toda guía marcada (`guia:` o etiqueta `guia`) esté oculta y bloqueada. Si alguna no lo está, no exporta. Esas capas, y las ocultas, no entran en el render y el servidor no las enciende. No sobrescribe el `.kra`.

En animación, si el prompt no pide otros formatos: secuencia PNG, spritesheet armado con Pillow (grilla configurable y JSON con ancho, alto, columnas, filas, fps y conteo de fotogramas) y video MP4. WebM o GIF si se piden. El video usa el `ffmpeg.exe` de Krita 5.2+ (`KRITA_FFMPEG_PATH`, `Program Files\Krita (x64)\bin` o la copia de Steam) o `ffmpeg` del PATH. Si no aparece, el error dice dónde se buscó. En dibujo estático el defecto es PNG; JPG u otro formato solo si el prompt lo pide.

## Estado

Etapa 4 lista para probar en Windows 11 con Krita 5.3.4 y Cursor (Grok Build). Los quince comandos de la v1 están en el servidor. Falta la batería automática de capturas y la documentación pública de la etapa 5.

## Licencia

MIT, copyright (c) 2026 Jorge Eduardo González Martínez.

El puente, la espera a que el lienzo quede libre y el trazo con `paintPath` adaptan código de [KritaPilot](https://github.com/jowinjohnchemban/kritapilot) (MIT, copyright (c) 2026 KritaPilot contributors). El aviso está en [`LICENSE`](LICENSE) y en los archivos derivados.
