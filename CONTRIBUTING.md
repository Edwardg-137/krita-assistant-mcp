# Contribuir

krita-assistant-mcp es un proyecto MIT. Los cambios se discuten en issues y pull requests del repositorio. La documentación y los nombres de comandos, capas y archivos `.design.md` van en español.

## Entorno

Windows 11, Python 3.10 o posterior y, para probar contra Krita de verdad, Krita 5.3.4 con el complemento activo. La instalación está en [`docs/instalacion.md`](docs/instalacion.md).

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest
```

`pytest` tiene que quedar en verde antes de abrir un pull request. No abre Krita: el puente de las pruebas es un objeto con `llamar(metodo, params)`.

## Batería de inspección

Para ver los 15 comandos sobre casos fijos, sin abrir Krita:

```powershell
.\.venv\Scripts\python.exe -m krita_assistant_mcp.pruebas_manuales --simulado
```

Con Krita abierto, el complemento activo y un documento que puedas dejar en segundo plano:

```powershell
.\.venv\Scripts\python.exe -m krita_assistant_mcp.pruebas_manuales
.\.venv\Scripts\python.exe -m krita_assistant_mcp.pruebas_manuales --comandos boceto,huesos
```

El reporte queda en `.krita-tests/corrida_YYYY-MM-DD_HH-MM-SS/reporte.md`, dentro de la carpeta desde la que lanzaste el comando. Revísalo a mano: las pruebas automáticas comprueban que el recorrido termina y que los enlaces existen, no que el trazo sea el que querías.

## Reglas del proyecto

- No hay IA generativa ni proveedores de imágenes. Un comando produce trazos y capas editables, o no produce nada.
- No hay `eval`, `exec` ni una consola remota dentro de Krita. Las operaciones nuevas se añaden al catálogo del complemento, con nombre fijo.
- Todo lo que modifica un `.kra` guardado en la carpeta de trabajo tiene respaldo previo en `.krita-backups/` y se puede deshacer. Si el documento cambió a mano después del paso de la IA, el deshacer se niega.
- Las capas `referencia:` se quedan bloqueadas, ocultas y fuera de `/exportar`.
- `/animar` no avanza sin el `approval_token` de un solo uso. No añadas un atajo que se salte esa pausa en el servidor.
- La ficha de cada etapa vive en `ETAPAS` (`server/krita_assistant_mcp/etapas.py`). El prompt, la capa, el trazo y lo que la etapa no debe hacer salen de ahí. Cómo extenderlo está en [`docs/arquitectura.md`](docs/arquitectura.md).

## Qué no se sube

`.gitignore` ya excluye `planeacion/`, `.krita-backups/`, `.krita-tests/`, entornos virtuales, `__pycache__/` y el token local. No fuerces esos archivos en un commit. El token y cualquier secreto se quedan en la máquina.

La planeación interna no forma parte del repositorio público. Si hace falta explicar una decisión, escríbela en `docs/` con tus palabras.
