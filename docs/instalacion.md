# Instalación manual en Windows 11

Probado con Krita 5.3.4 y Cursor (Grok Build). El servidor MCP usa el Python del sistema. El complemento corre dentro del Python que trae Krita.

Hace falta Python 3.10 o posterior en el PATH (`py -3`). No instales las dependencias del servidor dentro de Krita.

## 1. Servidor

En PowerShell:

```powershell
git clone https://github.com/Edwardg-137/krita-assistant-mcp.git
cd krita-assistant-mcp
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest
```

`pytest` tiene que terminar sin fallos antes de conectar Cursor. Esas pruebas simulan el socket del complemento; no dibujan en Krita.

`pip install -e .` deja dos comandos en el entorno virtual: `krita-assistant-mcp` (el servidor) y `krita-assistant-probar` (la batería de inspección). También puedes arrancarlos con `python -m krita_assistant_mcp` y `python -m krita_assistant_mcp.pruebas_manuales`.

## 2. Complemento de Krita

1. Cierra Krita si está abierto.
2. Abre `%APPDATA%\krita\pykrita\`. Si la carpeta no existe, créala.
3. Copia ahí, desde `plugin\pykrita\` del repositorio:
   - el archivo `krita_assistant_plugin.desktop`
   - la carpeta `krita_assistant_plugin` completa
4. Abre Krita 5.3.4.
5. Ve a **Configuración → Configurar Krita → Gestor de complementos de Python**.
6. Activa **Asistente de Krita**. Acepta y reinicia Krita.
7. Crea un documento (por ejemplo 1920×1080) o abre un `.kra`.
8. Mira la barra de estado: «Asistente de Krita escuchando en 127.0.0.1:47321.» También puedes usar **Herramientas → Scripts → Asistente de Krita: estado del puente**.

El complemento escribe el token en `%LOCALAPPDATA%\krita-assistant-mcp\token` la primera vez. No lo subas a git ni lo pegues en el chat.

## 3. Cursor (Grok Build)

Grok Build usa los servidores MCP configurados en Cursor. Edita `%USERPROFILE%\.cursor\mcp.json` (créalo si no existe) y deja el Python del entorno virtual:

```json
{
  "mcpServers": {
    "krita-assistant": {
      "command": "C:\\ruta\\krita-assistant-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "krita_assistant_mcp"],
      "env": {
        "KRITA_MCP_HOST": "127.0.0.1",
        "KRITA_MCP_PORT": "47321"
      }
    }
  }
}
```

Sustituye `C:\\ruta\\krita-assistant-mcp` por la ruta real. En JSON cada barra invertida va duplicada.

Reinicia Cursor o recarga los servidores MCP. `krita-assistant` debe aparecer con `krita_ping` y con los quince prompts: `idea`, `boceto`, `huesos`, `volumenes`, `lineart`, `color`, `sombras`, `detalles`, `poses-clave`, `transicion`, `timing`, `limpieza`, `exportar`, `revisar` y `animar`.

## 3b. Codex CLI

Codex CLI 0.179+ usa Agent Skills, no Custom Prompts. Edita `%USERPROFILE%\.codex\config.toml` sin borrar los otros `[mcp_servers.*]`:

```toml
[mcp_servers.krita-assistant]
command = 'C:\ruta\krita-assistant-mcp\.venv\Scripts\python.exe'
args = ['-m', 'krita_assistant_mcp']
tool_timeout_sec = 180
startup_timeout_sec = 30
instructions = "Asistente de Krita. Usa etapa_ejecutar para las etapas de dibujo y revisar. exportar_ejecutar exporta. animar_iniciar y animar_avanzar respetan el approval_token. No generes imágenes."

[mcp_servers.krita-assistant.env]
KRITA_MCP_HOST = '127.0.0.1'
KRITA_MCP_PORT = '47321'
```

Luego:

```powershell
.\.venv\Scripts\python.exe -m krita_assistant_mcp.instalar_codex
codex mcp list
```

Las skills quedan en `%USERPROFILE%\.agents\skills\idea\SKILL.md` y las catorce restantes. En Codex: `/skills` o `$idea`.

Orden de la primera sesión: abre Krita y un documento, y después el chat de Cursor. Así el token ya existe cuando arranca el servidor.

### Puerto y token

Los dos lados comparten el defecto `127.0.0.1` y el puerto `47321`.

| Variable | Dónde se lee | Defecto |
| :--- | :--- | :--- |
| `KRITA_MCP_HOST` | Krita y el servidor | `127.0.0.1`. `localhost` se trata igual. Una dirección pública o `0.0.0.0` se rechaza. |
| `KRITA_MCP_PORT` | Krita y el servidor | `47321`. Tiene que ser el mismo entero en los dos procesos. |
| `KRITA_MCP_TOKEN` | Krita y el servidor | Si no está definida, los dos leen `%LOCALAPPDATA%\krita-assistant-mcp\token`. Mínimo 16 caracteres. |

Para usar otro puerto, define la variable de usuario de Windows `KRITA_MCP_PORT` **antes** de abrir Krita y el mismo valor en `env` dentro de `mcp.json`. Si solo lo pones en `mcp.json`, Krita sigue en el puerto por defecto.

Si prefieres no usar el archivo de token, define `KRITA_MCP_TOKEN` como variable de usuario de Windows, reinicia Krita y repite el mismo valor en `env` del servidor. Los dos procesos tienen que ver el mismo secreto.

## 4. Comprobar la conexión

Con un documento abierto, en el chat:

1. Pide `krita_ping`. La respuesta incluye la versión de Krita (5.3.x) y el nombre del documento.
2. Pide `krita_capturar_lienzo`. El modelo recibe un PNG del lienzo.
3. Pide pintar un trazo en la capa `Boceto`, por ejemplo de `(120, 160)` a `(640, 420)`. En Krita aparece una capa raster y una línea hecha con el pincel (por defecto `c) Pencil-2`, o `b) Basic-1` si ese preset no está). Un `Ctrl+Z` quita el último paso nativo. `krita_deshacer` revierte juntos todos los pasos nativos de esa llamada.
4. Dibuja algo a mano y luego pide `krita_deshacer`. Debe negarse, para no borrar ese trazo.
5. Escribe `/boceto` (o elige el prompt en la lista de prompts MCP). El modelo debe capturar, pintar y volver a capturar. Los otros catorce prompts siguen el mismo camino: el texto le dice qué etapa es y la herramienta `etapa_ejecutar` hace el trabajo. `/animar` usa `animar_iniciar` y `/exportar` usa `exportar_ejecutar`.

## 5. Batería de inspección

Desde la carpeta de trabajo, con Krita abierto y el complemento activo:

```powershell
.\.venv\Scripts\python.exe -m krita_assistant_mcp.pruebas_manuales
.\.venv\Scripts\python.exe -m krita_assistant_mcp.pruebas_manuales --comandos boceto,huesos
```

Sin Krita:

```powershell
.\.venv\Scripts\python.exe -m krita_assistant_mcp.pruebas_manuales --simulado
```

La corrida crea `.krita-tests\corrida_YYYY-MM-DD_HH-MM-SS\` con `reporte.md`, `archivos\` y `capturas\`. Cada caso es un documento nuevo de 640×360. Krita pasa a ese documento; el que tenías abierto sigue en la lista, pero conviene guardarlo antes. Los respaldos de esos casos van a `.krita-backups\`, en la misma carpeta de trabajo.

El modo `--simulado` recorre el servidor y escribe el mismo reporte. Las capturas de ese modo no están pintadas por Krita.

## Si algo falla

- **No hay conexión con Krita.** Krita está cerrado, el complemento no está activo o el puerto no coincide. Reinicia Krita después de activar el complemento. La barra de estado tiene que citar `127.0.0.1` y el puerto.
- **Token ausente o inválido.** Krita y el servidor no leen el mismo secreto. Cierra ambos. No definas `KRITA_MCP_TOKEN` solo en uno de los dos lados. Si vas a dejar que Krita cree otro archivo, borra el token viejo antes de abrir Krita y no dejes la variable a medias.
- **El puerto está ocupado.** Otro Krita u otro programa ya usa el `47321`. Cierra el que sobre o cambia `KRITA_MCP_PORT` en los dos lados.
- **`KRITA_MCP_HOST` rechazado.** El valor no es `127.0.0.1` ni `localhost`. El puente no escucha en la red.
- **El trazo no se ve.** La capa `Boceto` puede estar oculta o debajo de otra. `krita_ping` dice cuál es la capa activa. *Instant Preview* se apaga solo durante la llamada y vuelve a su estado anterior.
- **Krita se queda pensando.** El puente espera a que el lienzo quede libre sin bloquear el hilo de la interfaz. Si un diálogo modal de Krita está abierto, ciérralo y repite la herramienta.
- **`/animar` no pasa a la etapa siguiente.** Es la pausa del servidor. Hace falta `animar_avanzar` con el `approval_token` que devolvió la etapa anterior. Un token ausente, distinto o ya usado no avanza.
- **`/exportar` no arranca el video.** Falta `ffmpeg`. El servidor busca `KRITA_FFMPEG_PATH`, luego `ffmpeg.exe` dentro de la instalación de Krita 5.2+ (`Program Files\Krita (x64)\bin` o la carpeta de Krita en Steam) y al final `ffmpeg` en el PATH. El mensaje de error dice dónde miró.
- **La batería no conecta.** Krita no está abierto o el token no coincide. Para probar el reporte sin Krita, añade `--simulado`.
