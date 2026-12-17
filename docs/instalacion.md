# Instalación manual en Windows 11

Probado como objetivo con Krita 5.3.4 y Cursor (Grok Build). El servidor MCP usa el Python del sistema. El complemento corre dentro del Python que trae Krita.

## 1. Servidor

En PowerShell, con Python 3.10 o posterior en el PATH (`py -3`):

```powershell
git clone https://github.com/Edwardg-137/krita-assistant-mcp.git
cd krita-assistant-mcp
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest
```

`pytest` tiene que terminar sin fallos antes de conectar Cursor. Esas pruebas simulan el socket del complemento; no dibujan en Krita.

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
      "args": ["-m", "krita_assistant_mcp"]
    }
  }
}
```

Sustituye `C:\\ruta\\krita-assistant-mcp` por la ruta real. En JSON cada barra invertida va duplicada.

Reinicia Cursor o recarga los servidores MCP. En la configuración MCP, `krita-assistant` debe aparecer con las herramientas `krita_ping`, `krita_capturar_lienzo`, `krita_pintar_trazo` y `krita_deshacer`, y el prompt `boceto`.

Orden de la primera sesión: abre Krita y un documento, y después el chat de Cursor. Así el token ya existe cuando arranca el servidor.

### Puerto y token

Los dos lados comparten el defecto `127.0.0.1` y el puerto `47321`. Para usar otro puerto, define la variable de usuario de Windows `KRITA_MCP_PORT` **antes** de abrir Krita y el mismo valor en `env` dentro de `mcp.json`. Si solo lo pones en `mcp.json`, Krita sigue en el puerto por defecto.

`KRITA_MCP_HOST` solo acepta `127.0.0.1` (o `localhost`, que se trata igual). Una dirección pública o `0.0.0.0` se rechaza.

Si prefieres no usar el archivo de token, define `KRITA_MCP_TOKEN` (16 caracteres o más) como variable de usuario de Windows, reinicia Krita y repite el mismo valor en `env` del servidor. Los dos procesos tienen que ver el mismo secreto.

## 4. Comprobar la Etapa 1

Con un documento abierto:

1. En el chat, pide usar `krita_ping`. La respuesta debe incluir la versión de Krita y el nombre del documento.
2. Pide `krita_capturar_lienzo`. El modelo debe recibir un PNG del lienzo.
3. Pide pintar un trazo en la capa `Boceto`, por ejemplo de `(120, 160)` a `(640, 420)`. En Krita aparece una capa raster y una línea hecha con el pincel (por defecto `c)_Pencil-2`, o el pincel básico si ese preset no está). Un `Ctrl+Z` quita el último paso nativo (el trazo). `krita_deshacer` revierte juntos todos los pasos nativos que Krita anotó en esa llamada.
4. Dibuja algo a mano y luego pide `krita_deshacer`. Debe negarse, para no borrar ese trazo.
5. Escribe `/boceto` (o elige el prompt `boceto` en la interfaz de prompts MCP). El texto que recibe el modelo le pide capturar, pintar con `krita_pintar_trazo` en una capa nueva y volver a capturar. Anota el nombre con el que Cursor muestra ese prompt: esta etapa sirve para confirmar esa sintaxis.

## Si algo falla

- **No hay conexión con Krita.** Krita está cerrado, el complemento no está activo o el puerto no coincide. Reinicia Krita después de activar el complemento.
- **token ausente o inválido.** Krita y el servidor no leen el mismo secreto. Cierra ambos, borra el token solo si vas a dejar que Krita cree otro, y no definas `KRITA_MCP_TOKEN` a medias.
- **El puerto está ocupado.** Otro Krita u otro programa ya usa el `47321`. Cierra el que sobre o cambia `KRITA_MCP_PORT` en los dos lados.
- **El trazo no se ve.** La capa `Boceto` puede estar oculta o debajo de otra. `krita_ping` dice cuál es la capa activa. *Instant Preview* se apaga solo durante la llamada y vuelve a su estado anterior.
- **Krita se queda pensando.** No hace falta pulsar nada: el puente espera a que el lienzo quede libre sin bloquear el hilo de la interfaz. Si un diálogo modal de Krita está abierto, ciérralo y repite la herramienta.
