# Arquitectura

```mermaid
flowchart LR
    IDE["IDE o CLI"] -- "MCP stdio" --> Servidor["Servidor Python"]
    Servidor -- "127.0.0.1 + token" --> Plugin["Complemento de Krita"]
    Plugin --> Documento["Documento abierto"]
    Servidor <--> Carpeta["Carpeta de trabajo<br/>.kra, .design.md,<br/>.krita-backups, .krita-tests"]
```

- **Servidor** (`server/krita_assistant_mcp/`): prompts de las 15 etapas, herramientas de bajo nivel, `.design.md`, respaldos, la pausa de `/animar` y el armado del spritesheet y del video.
- **Complemento** (`plugin/pykrita/krita_assistant_plugin/`): escucha en el ordenador local y aplica la API de Python de Krita 5.3 o posterior. El trabajo pesado entra por un socket y un temporizador lo ejecuta en el hilo de la interfaz.
- **Carpeta de trabajo:** `Path.cwd()` del proceso del servidor. No hay un directorio de proyecto fijo. Un `.kra` solo se respalda si ya está guardado dentro de esa carpeta.

Cursor arranca el servidor con `python -m krita_assistant_mcp`. El módulo `__main__` llama a `servidor.main`.

## Protocolo local

El complemento abre un socket solo en `127.0.0.1`. El puerto por defecto es `47321`. `KRITA_MCP_HOST` acepta `127.0.0.1` o `localhost`; cualquier otra dirección se rechaza en los dos lados, así que el puente no queda expuesto en la red.

Cada conexión lleva una línea JSON: identificador, token, método y parámetros. El servidor abre la conexión, escribe la línea, lee una línea de respuesta y cierra. El token sale de `KRITA_MCP_TOKEN` o de `%LOCALAPPDATA%\krita-assistant-mcp\token`, con un mínimo de 16 caracteres. Un token distinto recibe un error y no ejecuta nada.

No hay `eval`, `exec` ni una consola Python remota. El complemento solo despacha los métodos registrados en su catálogo.

## Respaldos

Antes de un comando que modifica un `.kra` guardado en la carpeta de trabajo, `respaldos.py` copia el archivo a:

```text
.krita-backups/<nombre-original>_YYYY-MM-DD_HH-MM-SS.kra
```

Si esa ruta ya existe, se añade un sufijo `-2`, `-3`, … La copia tiene que terminar entera; si falla, el comando de escritura no sigue. `krita_respaldar` hace la misma copia a mano.

`/revisar` y `/exportar` no crean respaldo: no cambian el `.kra`. `/idea` solo lo crea cuando el prompt pide preparar el lienzo o los grupos.

La carpeta `.krita-backups/` está en `.gitignore`. No forma parte del repositorio.

## Pinceles de Krita 5.3

Los comandos piden un **rol** (`boceto`, `tinta`, `relleno`, `sombra`, `detalle`, `borrador`), nunca un fragmento de nombre. Un texto como `Basic-5` coincide con varios presets del paquete base y se rechaza.

Al conectar, el servidor pide `pincel.listar` y recorre, en este orden, los nombres de Krita 5.3.5 (con espacios). El último de cada lista es el respaldo `b) Basic-1`, por si el paquete por defecto está desactivado. Un `.design.md` antiguo con `c)_Pencil-2` sigue resolviendo al preset instalado:

| Rol | Presets, en orden |
| :--- | :--- |
| `boceto` | `c) Pencil-2`, `c) Pencil-1 Hard`, `b) Basic-1` |
| `tinta` | `d) Ink-3 Gpen`, `d) Ink-2 Fineliner`, `b) Basic-1` |
| `relleno` | `b) Basic-1` |
| `sombra` | `b) Airbrush Soft`, `b) Basic-5 Size Opacity`, `b) Basic-1` |
| `detalle` | `b) Basic-5 Size Opacity`, `b) Basic-1` |
| `borrador` | `a) Eraser Circle`, `a) Eraser Soft`, `b) Basic-1` |

Si `## Pinceles` del `.design.md` (o del master) nombra un preset que está instalado, ese gana sobre la lista. La lista vive en `plugin/pykrita/krita_assistant_plugin/pinceles.py`.

Durante `paintPath` y `paintLine` el complemento apaga *Instant Preview*, espera a que el lienzo quede libre y lo restaura al terminar. `paintPath` usa el historial nativo de un solo paso. `paintLine` anota cuántos pasos creó Krita para que `krita_deshacer` los quite juntos.

## Capas `referencia:`

Una capa de referencia lleva el prefijo `referencia:` (o la etiqueta `referencia`). Se crea o se marca bloqueada y oculta. Los comandos de dibujo rechazan pintar en ella, moverla o usarla como destino.

`/exportar` recorre el árbol antes de renderizar. Si alguna capa `referencia:` o alguna guía marcada está visible o desbloqueada, la exportación no empieza. Una guía marcada es una capa con prefijo `guia:` o con etiqueta `guia`. Un grupo que solo se llama `Guías` no cuenta como guía marcada.

Las capas ocultas tampoco entran en el render. El servidor no las enciende para exportar y no sobrescribe el `.kra`.

## Qué se conservó de KritaPilot

El puente, la espera del lienzo, el historial y las operaciones de documento, capas, trazos, selección, filtros, SVG y animación adaptan código de KritaPilot (MIT). El aviso está en `LICENSE`. No se portó la capa de generación de imágenes: no hay módulo de proveedores ni una herramienta que pida una imagen generada.

## Cómo añadir o modificar un comando

Los quince están declarados una sola vez, en la tupla `ETAPAS` de `server/krita_assistant_mcp/etapas.py`. Cada ficha dice la capa en dibujo y en animación, el trazo, el rol, lo que la etapa no debe hacer y los métodos de Krita que tiene permitidos. `registrar_prompts` publica un prompt por ficha. El nombre del prompt es el del comando, sin la barra.

`ciclo.ejecutar_etapa` reparte el trabajo:

- `idea`, `revisar`, `exportar` y `animar` tienen un camino propio (`animar` ni siquiera entra: hay que usar `animar_iniciar`).
- `poses-clave`, `transicion`, `timing` y `limpieza` van a `animacion.py`.
- Cualquier otra ficha de `ETAPAS` cae en el ciclo de dibujo: leer el diseño, respaldar, capturar, pintar, capturar y registrar.

Para un comando nuevo de dibujo que quepa en ese ciclo:

1. Añade una `Etapa` a `ETAPAS`, con `metodos` limitados a lo que esa etapa puede llamar. `permitido` rechaza lo que no esté ahí y también la lista `PROHIBIDOS` (borrar capas, combinar, exportar capas, cortar la hoja, cerrar el documento).
2. Reinicia el servidor MCP. El prompt sale solo de `registrar_prompts`.
3. Si hace falta una operación que Krita aún no expone, añádela al complemento, regístrala en `catalogo.py` y nómbrala en `metodos`. Sin eso, el ciclo no la llama.
4. Cubre el caso en `tests/` con un puente falso que implemente `llamar(metodo, params)`. No hace falta abrir Krita.
5. Añade el caso reproducible en `pruebas_manuales.py` si la batería de inspección también debe recorrerlo.

Para cambiar el defecto de una etapa que ya existe, edita su ficha. No hace falta duplicar la regla en el prompt: `render_prompt` la lee de la ficha. Un ajuste de un solo archivo sigue pudiendo vivir en `## Etapas` o `## Pinceles` del `.design.md`, y el prompt del usuario sigue ganando a los dos.

No añadas generación de imágenes, `eval` ni un camino de escritura que se salte el respaldo.
