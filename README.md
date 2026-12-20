# krita-assistant-mcp

Servidor MCP libre (MIT) que conecta un IDE o un CLI con Krita 5.3+ para asistir el dibujo y la animación cuadro a cuadro. La versión 1.0.0 trae los 15 comandos del flujo, de la idea a la exportación.

El modelo propone trazos, capas y fotogramas editables dentro de Krita. Quien dibuja revisa, corrige o deshace cada paso. El resultado no es una imagen plana pegada encima del lienzo.

## Qué es

- Un servidor MCP en Python. Habla por `stdio` con Cursor (Grok Build), Codex CLI u otro cliente MCP.
- Un complemento de Krita que ejecuta esas órdenes sobre el documento abierto: capas, pinceles, trazos, selección, filtros, SVG y línea de tiempo.
- Un archivo hermano `<trabajo>.design.md` para que el siguiente paso respete el estilo, la paleta y las decisiones ya tomadas.
- Trazos del motor de pinceles de Krita. `paintPath` deja el trazo en un solo paso de historial. `paintLine` lleva presión y el servidor lo deshace de un golpe.

## Qué no es

- No genera imágenes ni incluye proveedores de IA generativa. Si hace falta una referencia, va a una capa `referencia:` bloqueada y oculta, y `/exportar` no la saca.
- No corre un modelo propio: usa el modelo del IDE o del CLI.
- No ejecuta código arbitrario dentro de Krita. No hay `eval` ni una consola remota.
- No pisa trabajo a mano. Antes de modificar un `.kra` guardado en la carpeta de trabajo, copia el archivo a `.krita-backups/`. Si el documento cambió en Krita después del último paso de la IA, `krita_deshacer` se niega.

## Requisitos

- Windows 11.
- Krita 5.3.4 (el complemento apunta a Krita 5.3 o posterior).
- Python 3.10 o posterior **del sistema**, para el servidor. Krita usa el Python que trae consigo; no instales el SDK de MCP dentro de Krita.
- Cursor con Grok Build, Codex CLI, u otro cliente MCP que hable `stdio`.

La guía paso a paso está en [`docs/instalacion.md`](docs/instalacion.md).

## Arquitectura

```mermaid
flowchart LR
    IDE["IDE o CLI"] -- "MCP stdio" --> Servidor["Servidor Python"]
    Servidor -- "127.0.0.1 + token" --> Plugin["Complemento de Krita"]
    Plugin --> Documento["Documento abierto"]
    Servidor <--> Carpeta["Carpeta de trabajo"]
```

No hay una carpeta raíz fija. Los `.kra`, los `.design.md`, `.krita-backups/` y `.krita-tests/` viven en la carpeta donde esté abierto el IDE o el CLI.

El complemento escucha solo en `127.0.0.1`. Cada petición lleva un token secreto (`KRITA_MCP_TOKEN` o el archivo que crea Krita en `%LOCALAPPDATA%\krita-assistant-mcp\token`). El detalle del protocolo, los pinceles, las capas de referencia y cómo añadir un comando está en [`docs/arquitectura.md`](docs/arquitectura.md).

## Los 15 comandos

En Cursor se invocan como `/idea`, `/boceto` y el resto igual. En Codex CLI son Agent Skills: `$idea`, `$boceto`, o `/skills`. La referencia de capas, trazos, presión y exportación está en [`docs/comandos.md`](docs/comandos.md).

| Comando | Qué hace |
| :--- | :--- |
| `idea` | Crea o actualiza el `.design.md`. No dibuja. Prepara el lienzo solo si el prompt lo pide. |
| `boceto` | Masas y línea de acción en una capa raster, con un solo Ctrl+Z. |
| `huesos` | Esqueleto guía. Vector SVG en dibujo estático; raster en animación. |
| `volumenes` | Maniquí sobre los huesos. Misma excepción de capa que `huesos`. |
| `lineart` | Línea limpia con tinta y presión. |
| `color` | Colores base en capas propias, debajo del lineart. |
| `sombras` | Luces y sombras en una capa aparte. |
| `detalles` | Textura y acabado, sin cambiar la pose. |
| `poses-clave` | Extremos y breakdowns en una capa raster animada, con papel cebolla. |
| `transicion` | Intermedios, o el espacio y las guías para dibujarlos a mano. |
| `timing` | Exposición y ritmo (en 1s, en 2s, pausas). No redibuja las poses. |
| `limpieza` | Tinta final de cada fotograma en una capa nueva. |
| `exportar` | PNG en dibujo. En animación, spritesheet y video, sin capas de referencia. |
| `revisar` | Solo lectura: capturas y contraste con el `.design.md`. |
| `animar` | Encadena etapas y se detiene entre una y otra hasta la aprobación en el chat. |

Manda la instrucción del prompt, luego `<trabajo>.design.md`, luego el `master-<nombre>.design.md` enlazado y, al final, el valor por defecto del servidor.

## `.design.md` y `master-*.design.md`

Junto a `Zarek-saltar.kra` vive `Zarek-saltar.design.md`. Ahí están el sujeto, el estilo, las proporciones, la paleta, los pinceles por rol, las capas y el registro de cada comando. Si el encabezado apunta a `master-zarek.design.md`, ese archivo guarda lo que no cambia de un dibujo a otro (identidad, paleta oficial, reglas).

Las entradas de `## Decisiones` no se borran: solo se agregan. Al terminar un comando, `## Registro` anota la fecha, las capas y la ruta del respaldo.

## Instalación rápida

```powershell
git clone https://github.com/Edwardg-137/krita-assistant-mcp.git
cd krita-assistant-mcp
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Copia `plugin\pykrita\krita_assistant_plugin.desktop` y la carpeta `plugin\pykrita\krita_assistant_plugin` a `%APPDATA%\krita\pykrita\`. En Krita 5.3.4 activa **Asistente de Krita** en **Configuración → Configurar Krita → Gestor de complementos de Python** y reinicia Krita.

En `%USERPROFILE%\.cursor\mcp.json`:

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

Abre Krita y un documento antes que el chat, para que el token ya exista. Sustituye la ruta por la tuya. En JSON cada barra invertida va duplicada.

### Codex CLI

Codex CLI lee `%USERPROFILE%\.codex\config.toml` y las skills de `%USERPROFILE%\.agents\skills\`. Conserva el resto de servidores que ya tengas. Añade o actualiza solo este bloque:

```toml
[mcp_servers.krita-assistant]
command = 'C:\krita-assistant-mcp\.venv\Scripts\python.exe'
args = ['-m', 'krita_assistant_mcp']
tool_timeout_sec = 180
startup_timeout_sec = 30
instructions = "Asistente de Krita. Usa etapa_ejecutar para idea, boceto, huesos, volumenes, lineart, color, sombras, detalles, poses-clave, transicion, timing, limpieza y revisar. exportar_ejecutar exporta. animar_iniciar abre /animar y animar_avanzar exige el approval_token. No generes imágenes."

[mcp_servers.krita-assistant.env]
KRITA_MCP_HOST = '127.0.0.1'
KRITA_MCP_PORT = '47321'
```

`tool_timeout_sec = 180` evita que un trazo largo, un spritesheet o ffmpeg corten a los 60 s. El `inputSchema` de cada herramienta queda por debajo de 5 000 bytes UTF-8, el tope por defecto de Codex CLI.

Instala las 15 skills (también quedan en el repo, en `.agents/skills/`):

```powershell
.\.venv\Scripts\python.exe -m krita_assistant_mcp.instalar_codex
```

Tras `pip install -e .` el mismo paso es `krita-assistant-instalar-codex`. Comprueba con `codex mcp list`. En el chat, `/skills` o `$boceto`.

| Variable | Defecto | Uso |
| :--- | :--- | :--- |
| `KRITA_MCP_HOST` | `127.0.0.1` | Solo loopback. Cualquier otra dirección se rechaza. |
| `KRITA_MCP_PORT` | `47321` | El mismo valor en Krita y en el servidor. |
| `KRITA_MCP_TOKEN` | archivo local | Secreto compartido, mínimo 16 caracteres. |

## Pruebas

`pytest` no abre Krita. Cubre el protocolo, el `.design.md`, los respaldos, las capas de referencia, la pausa de `/animar` y el spritesheet.

```powershell
.\.venv\Scripts\python.exe -m pytest
```

La batería de inspección sí recorre los 15 comandos y deja un reporte para mirar a mano. Con Krita abierto y el complemento activo, desde la carpeta de trabajo:

```powershell
.\.venv\Scripts\python.exe -m krita_assistant_mcp.pruebas_manuales
```

Sin Krita, el mismo recorrido usa un documento en memoria. Las capturas de ese modo no salen del motor de pinceles:

```powershell
.\.venv\Scripts\python.exe -m krita_assistant_mcp.pruebas_manuales --simulado
.\.venv\Scripts\python.exe -m krita_assistant_mcp.pruebas_manuales --comandos boceto,huesos
```

Tras `pip install -e .` el mismo programa se llama `krita-assistant-probar`. La salida queda en la carpeta actual:

```text
.krita-tests/corrida_YYYY-MM-DD_HH-MM-SS/
├── reporte.md
├── archivos/
└── capturas/
```

`reporte.md` tiene la tabla (comando, estado, duración, respaldo en `.krita-backups/`, cambios en `.design.md`) y una sección por comando con la captura de antes, la de después y el enlace al `.kra`. La batería crea un documento nuevo por caso. Guarda el tuyo antes: Krita cambia el documento activo y no cierra el que ya tenías.

En `/animar`, el servidor sigue exigiendo un `approval_token` entre etapas. La batería presenta ese token y avanza, porque no hay un chat esperando. En Cursor la pausa la confirma quien dibuja.

## Licencia

MIT, copyright (c) 2026 Jorge Eduardo González Martínez. El texto está en [`LICENSE`](LICENSE).

El puente local, la espera a que el lienzo quede libre, el conteo de pasos del historial y las operaciones de documento, capas, trazos, selección, filtros, SVG y animación adaptan código de [KritaPilot](https://github.com/jowinjohnchemban/kritapilot) (MIT, copyright (c) 2026 KritaPilot contributors). El aviso de copyright de ese proyecto se conserva en `LICENSE` y en los archivos derivados. Esta versión no incluye su capa de generación de imágenes.

Para proponer cambios, lee [`CONTRIBUTING.md`](CONTRIBUTING.md).
