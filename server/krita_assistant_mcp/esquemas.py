"""Esquemas MCP aptos para GPT y Codex CLI.

El SDK publica `anyOf` con null, `title` en cada campo y arrays con `items: {}`.
GPT y Codex CLI rechazan esos constructos, y Codex compacta el `inputSchema`
cuando supera 5 000 bytes UTF-8. Esta pasada deja `type`, `properties`, `items`
y `required`, sin perder parámetros.
"""

from copy import deepcopy

LIMITE_CODEX = 5000
LIMITE_HOLGURA = 4500

_ITEMS = {
    "puntos": {"type": "array", "items": {"type": "number"}},
    "horizontal": {"type": "number"},
    "vertical": {"type": "number"},
    "etapas": {"type": "string"},
    "formatos": {"type": "string"},
    "grupos": {"type": "string"},
    "capas": {"type": "string"},
    "capas_captura": {"type": "string"},
    "paleta": {"type": "object", "properties": {}, "additionalProperties": True},
    "zonas": {"type": "object", "properties": {}, "additionalProperties": True},
    "trazos": {"type": "object", "properties": {}, "additionalProperties": True},
    "fotogramas": {"type": "object", "properties": {}, "additionalProperties": True},
    "claves": {"type": "object", "properties": {}, "additionalProperties": True},
    "smears": {"type": "object", "properties": {}, "additionalProperties": True},
    "borrar_claves": {"type": "integer"},
    "pausas": {"type": "object", "properties": {}, "additionalProperties": True},
}

_PROHIBIDOS = frozenset(
    {
        "anyOf",
        "oneOf",
        "allOf",
        "not",
        "$ref",
        "$defs",
        "definitions",
        "prefixItems",
        "unevaluatedProperties",
        "patternProperties",
        "if",
        "then",
        "else",
        "dependentSchemas",
        "dependentRequired",
        "contains",
        "propertyNames",
    }
)


def esquema_gpt(esquema, campo=None):
    """Copia el esquema y lo deja válido para GPT / Codex CLI."""
    return _nodo(deepcopy(esquema) if isinstance(esquema, dict) else {"type": "object", "properties": {}}, campo)


def aplicar_esquemas_gpt(mcp) -> None:
    """Reescribe in situ el inputSchema de cada herramienta registrada."""
    for tool in mcp._tool_manager.list_tools():
        tool.parameters = esquema_gpt(tool.parameters)


def bytes_esquema(esquema) -> int:
    import json

    return len(json.dumps(esquema, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def problemas_gpt(esquema, ruta="$"):
    """Lista de incumplimientos. Vacía si el esquema es estricto para GPT."""
    fallos = []
    _revisar(esquema, ruta, fallos)
    return fallos


def _nodo(nodo, campo):
    if not isinstance(nodo, dict):
        return {"type": "string"}
    if "anyOf" in nodo or "oneOf" in nodo:
        nodo = _aplanar_union(nodo)
    nodo.pop("title", None)
    nodo.pop("default", None)
    for clave in list(nodo):
        if clave in _PROHIBIDOS:
            nodo.pop(clave, None)
    tipo = nodo.get("type")
    tipos = tipo if isinstance(tipo, list) else [tipo]
    if "object" in tipos or "properties" in nodo:
        if not isinstance(tipo, list):
            nodo["type"] = "object"
        props = nodo.get("properties")
        if not isinstance(props, dict):
            props = {}
        nodo["properties"] = {nombre: _nodo(valor, nombre) for nombre, valor in props.items()}
        requeridos = nodo.get("required")
        if isinstance(requeridos, list):
            nodo["required"] = [nombre for nombre in requeridos if nombre in nodo["properties"]]
            if not nodo["required"]:
                nodo.pop("required", None)
        elif "required" in nodo:
            nodo.pop("required", None)
    if "array" in tipos or "items" in nodo:
        if not isinstance(nodo.get("type"), list):
            nodo["type"] = "array"
        items = nodo.get("items")
        if not isinstance(items, dict) or not items:
            nodo["items"] = deepcopy(_ITEMS.get(campo) or {"type": "string"})
        else:
            nodo["items"] = _nodo(items, campo)
    if "type" not in nodo:
        if "enum" in nodo:
            nodo["type"] = "string"
        elif "properties" in nodo:
            nodo["type"] = "object"
        elif "items" in nodo:
            nodo["type"] = "array"
        else:
            nodo["type"] = "string"
    return nodo


def _aplanar_union(nodo):
    opciones = nodo.get("anyOf") or nodo.get("oneOf") or []
    tipos = []
    items = None
    extra_objeto = None
    resto = {clave: valor for clave, valor in nodo.items() if clave not in {"anyOf", "oneOf", "title", "default"}}
    for opcion in opciones:
        if not isinstance(opcion, dict):
            continue
        tipo = opcion.get("type")
        if tipo == "null" or tipo is None and not opcion:
            continue
        if isinstance(tipo, list):
            for parte in tipo:
                if parte != "null" and parte not in tipos:
                    tipos.append(parte)
        elif tipo and tipo not in tipos:
            tipos.append(tipo)
        if tipo == "array" or "items" in opcion:
            items = opcion.get("items")
        if tipo == "object":
            extra_objeto = opcion
        if tipo is None and ("properties" in opcion or "items" in opcion):
            if "items" in opcion and "array" not in tipos:
                tipos.append("array")
                items = opcion.get("items")
            if "properties" in opcion and "object" not in tipos:
                tipos.append("object")
                extra_objeto = opcion
    if not tipos:
        resto["type"] = "string"
        return resto
    resto["type"] = tipos[0] if len(tipos) == 1 else tipos
    if "array" in tipos:
        resto["items"] = items if isinstance(items, dict) else {}
    if "object" in tipos:
        fuente = extra_objeto or {}
        resto["properties"] = fuente.get("properties") or {}
        if "additionalProperties" in fuente:
            resto["additionalProperties"] = fuente["additionalProperties"]
        else:
            resto["additionalProperties"] = True
    return resto


def _revisar(nodo, ruta, fallos):
    if not isinstance(nodo, dict):
        fallos.append("%s: el nodo no es un objeto" % ruta)
        return
    for clave in _PROHIBIDOS:
        if clave in nodo:
            fallos.append("%s: constructo no soportado %s" % (ruta, clave))
    tipo = nodo.get("type")
    if tipo is None:
        fallos.append("%s: falta type" % ruta)
    tipos = tipo if isinstance(tipo, list) else [tipo]
    if "array" in tipos:
        items = nodo.get("items")
        if not isinstance(items, dict) or not items:
            fallos.append("%s: array sin items" % ruta)
        else:
            _revisar(items, ruta + ".items", fallos)
    if "object" in tipos or "properties" in nodo:
        props = nodo.get("properties")
        if props is None:
            fallos.append("%s: object sin properties" % ruta)
        elif not isinstance(props, dict):
            fallos.append("%s: properties no es objeto" % ruta)
        else:
            for nombre, sub in props.items():
                _revisar(sub, ruta + "." + nombre, fallos)
        requeridos = nodo.get("required")
        if requeridos is not None:
            if not isinstance(requeridos, list):
                fallos.append("%s: required no es lista" % ruta)
            else:
                for nombre in requeridos:
                    if nombre not in (props or {}):
                        fallos.append("%s: required nombra %s y no está en properties" % (ruta, nombre))
