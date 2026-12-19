"""Lectura y escritura de `<trabajo>.design.md` y `master-<nombre>.design.md`.

La precedencia de una decisión es: instrucción del prompt, el archivo del
trabajo, el master enlazado y, al final, el valor por defecto del servidor.
Las entradas de `## Decisiones` solo se agregan. El texto que el usuario
escribió a mano se conserva.
"""

import re
from datetime import datetime
from pathlib import Path

from krita_assistant_mcp.rutas import dentro_del_workspace, resolver_en_workspace, workspace_actual
from krita_assistant_plugin.pinceles import ROLES

_TITULO = re.compile(r"^#\s+(.+?)\s*$")
_SECCION = re.compile(r"^##\s+(.+?)\s*$")
_CAMPO = re.compile(r"^(\s*-\s*)([^:]+):(.*)$")
APPEND_ONLY = {"decisiones", "reglas y decisiones"}
PROSA = {
    "Sujeto",
    "Estilo",
    "Proporciones",
    "Referencias",
    "Pendientes",
    "Identidad y sujeto",
}
PINCELES_INICIALES = {
    "boceto": "c)_Pencil-2",
    "tinta": "d)_Ink-3_Gpen",
    "relleno": "b)_Basic-1",
    "sombra": "b)_Airbrush_Soft",
    "detalle": "b)_Basic-5_Size_Opacity",
    "borrador": "a)_Eraser_Circle",
}


class ErrorDiseno(ValueError):
    """El archivo de diseño no se puede leer o no está en la carpeta de trabajo."""


class _Doc:
    def __init__(self, titulo, secciones):
        self.titulo = titulo
        self.secciones = secciones

    def indice(self, nombre):
        clave = nombre.strip().lower()
        for i, (titulo, _cuerpo) in enumerate(self.secciones):
            if titulo.strip().lower() == clave:
                return i
        return None

    def cuerpo(self, nombre):
        i = self.indice(nombre)
        if i is None:
            return None
        return self.secciones[i][1]

    def poner(self, nombre, cuerpo):
        i = self.indice(nombre)
        texto = "" if cuerpo is None else str(cuerpo).strip("\n")
        if i is None:
            self.secciones.append((nombre, texto))
        else:
            self.secciones[i] = (self.secciones[i][0], texto)

    def poner_antes(self, nombre, cuerpo, ancla):
        if self.indice(nombre) is not None:
            self.poner(nombre, cuerpo)
            return
        texto = "" if cuerpo is None else str(cuerpo).strip("\n")
        i = self.indice(ancla)
        if i is None:
            self.secciones.append((nombre, texto))
        else:
            self.secciones.insert(i, (nombre, texto))


def _lleno(valor) -> bool:
    if valor is None:
        return False
    if isinstance(valor, str):
        return valor.strip() != ""
    if isinstance(valor, (list, dict)):
        return len(valor) > 0
    return True


def precedencia(prompt, trabajo, master, defecto=None):
    """Devuelve (valor, origen) con origen en prompt, trabajo, master o defecto."""
    if prompt is not None and not (isinstance(prompt, str) and prompt.strip() == ""):
        return prompt, "prompt"
    if _lleno(trabajo):
        return trabajo, "trabajo"
    if _lleno(master):
        return master, "master"
    return defecto, "defecto"


def exigir_design(ruta, workspace=None) -> Path:
    """Acepta una ruta absoluta aunque el cwd del servidor no sea la carpeta de trabajo.

    Una ruta relativa sigue teniendo que quedar dentro del workspace.
    """
    candidato = Path(ruta)
    if candidato.is_absolute():
        path = candidato.resolve()
    else:
        try:
            path = resolver_en_workspace(ruta, workspace)
        except ValueError as exc:
            raise ErrorDiseno(str(exc)) from exc
    if not path.name.endswith(".design.md"):
        raise ErrorDiseno("El archivo tiene que llamarse <trabajo>.design.md o master-<nombre>.design.md.")
    return path


def es_master(ruta: Path) -> bool:
    return ruta.name.startswith("master-")


def parsear(texto: str) -> _Doc:
    lineas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    titulo = ""
    secciones = []
    actual = None
    cuerpo = []
    for linea in lineas:
        titulo_doc = _TITULO.match(linea) if actual is None and not secciones else None
        seccion = _SECCION.match(linea)
        if titulo_doc and not titulo:
            titulo = titulo_doc.group(1).strip()
            continue
        if seccion:
            if actual is not None:
                secciones.append((actual, "\n".join(cuerpo).strip("\n")))
            actual = seccion.group(1).strip()
            cuerpo = []
            continue
        if actual is None:
            if linea.strip() and not titulo:
                titulo = linea.strip("# ").strip()
            continue
        cuerpo.append(linea)
    if actual is not None:
        secciones.append((actual, "\n".join(cuerpo).strip("\n")))
    return _Doc(titulo or "Sin título", secciones)


def serializar(doc: _Doc) -> str:
    partes = ["# " + (doc.titulo or "Sin título"), ""]
    for nombre, cuerpo in doc.secciones:
        partes.append("## " + nombre)
        if cuerpo.strip():
            partes.append(cuerpo.strip("\n"))
        partes.append("")
    return "\n".join(partes).rstrip() + "\n"


def _campos(cuerpo: str) -> dict:
    salida = {}
    for linea in (cuerpo or "").splitlines():
        encontrado = _CAMPO.match(linea)
        if not encontrado:
            continue
        salida[encontrado.group(2).strip().lower()] = encontrado.group(3).strip()
    return salida


def _filas(cuerpo: str):
    filas = []
    for linea in (cuerpo or "").splitlines():
        if not linea.strip().startswith("|"):
            continue
        celdas = [celda.strip() for celda in linea.strip().strip("|").split("|")]
        if not celdas or not celdas[0] or set(celdas[0]) <= set("-: "):
            continue
        if celdas[0].lower() in {"uso", "rol", "capa", "etapa"}:
            continue
        filas.append(celdas)
    return filas


def _pinceles(cuerpo: str) -> dict:
    salida = {}
    for celdas in _filas(cuerpo):
        rol = celdas[0].strip().lower()
        preset = celdas[1].strip() if len(celdas) > 1 else ""
        detalle = celdas[2].strip() if len(celdas) > 2 else ""
        notas = celdas[3].strip() if len(celdas) > 3 else ""
        salida[rol] = {"preset": preset, "detalle": detalle, "notas": notas}
    return salida


def _paleta(cuerpo: str) -> list:
    salida = []
    for celdas in _filas(cuerpo):
        salida.append(
            {
                "uso": celdas[0],
                "color": celdas[1] if len(celdas) > 1 else "",
                "notas": celdas[2] if len(celdas) > 2 else "",
            }
        )
    return salida


def _etapas(cuerpo: str) -> dict:
    """Filas de `## Etapas`: capa, trazo, rol y presión por comando."""
    salida = {}
    for celdas in _filas(cuerpo):
        nombre = celdas[0].strip().lower().lstrip("/")
        if not nombre:
            continue
        datos = {}
        for clave, indice in (("capa", 1), ("trazo", 2), ("rol", 3), ("presion", 4)):
            if len(celdas) > indice and celdas[indice].strip():
                datos[clave] = celdas[indice].strip()
        salida[nombre] = datos
    return salida


def _tabla_etapas(etapas: dict) -> str:
    lineas = [
        "| etapa | capa | trazo | rol | presión |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for nombre, datos in etapas.items():
        lineas.append(
            "| %s | %s | %s | %s | %s |"
            % (
                nombre,
                datos.get("capa") or "",
                datos.get("trazo") or "",
                datos.get("rol") or "",
                datos.get("presion") or "",
            )
        )
    return "\n".join(lineas)


def _viñetas(cuerpo: str) -> list:
    return [linea.strip()[2:].strip() for linea in (cuerpo or "").splitlines() if linea.strip().startswith("- ")]


def interpretar(doc: _Doc, master: bool = False) -> dict:
    textos = {}
    for nombre, _cuerpo in doc.secciones:
        if nombre in PROSA or nombre.lower() in APPEND_ONLY:
            textos[nombre] = doc.cuerpo(nombre) or ""
    campos = _campos(doc.cuerpo("Trabajo") or "")
    return {
        "titulo": doc.titulo,
        "master": master,
        "campos": campos,
        "textos": textos,
        "pinceles": _pinceles(doc.cuerpo("Pinceles") or ""),
        "paleta": _paleta(doc.cuerpo("Paleta") or ""),
        "etapas": _etapas(doc.cuerpo("Etapas") or ""),
        "decisiones": _viñetas(doc.cuerpo("Decisiones") or doc.cuerpo("Reglas y decisiones") or ""),
        "registro": _viñetas(doc.cuerpo("Registro") or ""),
    }


def _texto(vista, nombre):
    return (vista.get("textos") or {}).get(nombre, "")


def efecto(trabajo: dict, maestro: dict | None) -> dict:
    maestro = maestro or {}

    def prosa(origen, heredado):
        valor, fuente = precedencia(None, _texto(trabajo, origen).strip(), _texto(maestro, heredado).strip(), "")
        return {"valor": valor, "origen": fuente}

    pinceles = {}
    roles = set(trabajo.get("pinceles") or {}) | set(maestro.get("pinceles") or {}) | set(ROLES)
    for rol in roles:
        pedido_trabajo = ((trabajo.get("pinceles") or {}).get(rol) or {}).get("preset")
        pedido_master = ((maestro.get("pinceles") or {}).get(rol) or {}).get("preset")
        preset, fuente = precedencia(None, pedido_trabajo, pedido_master, None)
        if preset:
            pinceles[rol] = {"preset": preset, "origen": fuente}
    tipo, origen_tipo = precedencia(None, (trabajo.get("campos") or {}).get("tipo"), None, "dibujo")
    return {
        "tipo": tipo,
        "origen_tipo": origen_tipo,
        "lienzo": (trabajo.get("campos") or {}).get("lienzo") or "",
        "master": (trabajo.get("campos") or {}).get("master") or "",
        "sujeto": prosa("Sujeto", "Identidad y sujeto"),
        "estilo": prosa("Estilo", "Estilo"),
        "proporciones": prosa("Proporciones", "Proporciones"),
        "pinceles": pinceles,
        "paleta": trabajo.get("paleta") or maestro.get("paleta") or [],
    }


def _cargar_maestro(enlace, carpeta, workspace):
    if not enlace:
        return None, None
    nombre = Path(str(enlace).strip())
    carpeta = Path(carpeta).resolve()
    if nombre.is_absolute():
        ruta = nombre.resolve()
    else:
        ruta = (carpeta / nombre).resolve()
    try:
        ruta.relative_to(carpeta)
    except ValueError:
        if not dentro_del_workspace(ruta, workspace):
            return None, "El master enlazado queda fuera de la carpeta del diseño."
    if not ruta.name.endswith(".design.md"):
        return None, "El master tiene que ser un archivo .design.md."
    if not ruta.is_file():
        return None, "No se encontró el master %s." % enlace
    maestro = interpretar(parsear(ruta.read_text(encoding="utf-8")), master=True)
    maestro["ruta"] = str(ruta)
    return maestro, None


def leer(ruta, workspace=None) -> dict:
    workspace = workspace or workspace_actual()
    path = exigir_design(ruta, workspace)
    if not path.is_file():
        raise ErrorDiseno("No existe %s." % path.name)
    doc = parsear(path.read_text(encoding="utf-8"))
    vista = interpretar(doc, master=es_master(path))
    vista["ruta"] = str(path)
    maestro, aviso = (None, None)
    if not es_master(path):
        maestro, aviso = _cargar_maestro(vista["campos"].get("master"), path.parent, workspace)
    vista["maestro"] = maestro
    vista["aviso_master"] = aviso
    vista["efectivo"] = efecto(vista, maestro)
    return vista


def valor(clave, *, prompt=None, trabajo=None, master=None, defecto=None, workspace=None):
    """Resuelve `estilo` o `pincel.<rol>` con la precedencia del sistema."""
    if isinstance(trabajo, (str, Path)):
        trabajo = leer(trabajo, workspace)
    if isinstance(master, (str, Path)):
        master = interpretar(parsear(Path(master).read_text(encoding="utf-8")), master=True)
    trabajo = trabajo or {}
    if master is None:
        master = trabajo.get("maestro") or {}
    if clave.startswith("pincel."):
        rol = clave.split(".", 1)[1].strip().lower()
        pedido_trabajo = ((trabajo.get("pinceles") or {}).get(rol) or {}).get("preset")
        pedido_master = ((master.get("pinceles") or {}).get(rol) or {}).get("preset")
        return precedencia(prompt, pedido_trabajo, pedido_master, defecto)
    mapa = {
        "estilo": ("Estilo", "Estilo"),
        "sujeto": ("Sujeto", "Identidad y sujeto"),
        "proporciones": ("Proporciones", "Proporciones"),
        "referencias": ("Referencias", "Referencias"),
    }
    if clave in mapa:
        origen, heredado = mapa[clave]
        return precedencia(
            prompt,
            _texto(trabajo, origen).strip(),
            _texto(master, heredado).strip(),
            defecto,
        )
    return precedencia(
        prompt,
        (trabajo.get("campos") or {}).get(clave),
        (master.get("campos") or {}).get(clave) if master else None,
        defecto,
    )


def _tabla_pinceles(pinceles: dict) -> str:
    lineas = [
        "| rol | preset en Krita | tamaño / opacidad | notas |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for rol in list(ROLES) + [nombre for nombre in pinceles if nombre not in ROLES]:
        datos = pinceles.get(rol) or {}
        lineas.append(
            "| %s | %s | %s | %s |"
            % (rol, datos.get("preset") or "", datos.get("detalle") or "", datos.get("notas") or "")
        )
    return "\n".join(lineas)


def _tabla_paleta(filas) -> str:
    lineas = ["| uso | color (hex) | notas |", "| :--- | :--- | :--- |"]
    for fila in filas:
        lineas.append("| %s | %s | %s |" % (fila.get("uso") or "", fila.get("color") or "", fila.get("notas") or ""))
    return "\n".join(lineas)


def _plantilla_trabajo(titulo, archivo) -> _Doc:
    pinceles = {rol: {"preset": PINCELES_INICIALES[rol], "detalle": "", "notas": ""} for rol in ROLES}
    secciones = [
        (
            "Trabajo",
            "\n".join(
                [
                    "- archivo: %s" % archivo,
                    "- master: ",
                    "- tipo: dibujo",
                    "- lienzo: ",
                    "- fps y duración: ",
                ]
            ),
        ),
        ("Sujeto", ""),
        ("Estilo", ""),
        ("Proporciones", ""),
        ("Paleta", _tabla_paleta([])),
        ("Pinceles", _tabla_pinceles(pinceles)),
        ("Capas", "| capa | tipo | etapa | creada por | bloqueada |\n| :--- | :--- | :--- | :--- | :--- |"),
        ("Referencias", ""),
        ("Decisiones", "- YYYY-MM-DD: qué se decidió y por qué."),
        ("Registro", ""),
        ("Pendientes", ""),
    ]
    return _Doc(titulo, secciones)


def _plantilla_master(titulo) -> _Doc:
    pinceles = {rol: {"preset": PINCELES_INICIALES[rol], "detalle": "", "notas": ""} for rol in ROLES}
    secciones = [
        ("Identidad y sujeto", ""),
        ("Estilo", ""),
        ("Proporciones", ""),
        ("Paleta", _tabla_paleta([])),
        ("Pinceles", _tabla_pinceles(pinceles)),
        ("Reglas y decisiones", "- YYYY-MM-DD: qué no cambia y por qué."),
        ("Archivos vinculados", ""),
    ]
    return _Doc(titulo, secciones)


def _actualizar_campos(doc: _Doc, cambios: dict):
    cuerpo = doc.cuerpo("Trabajo")
    if cuerpo is None:
        cuerpo = ""
    mapa = {}
    for clave in ("archivo", "master", "tipo", "lienzo", "fps y duración"):
        if clave in cambios and cambios[clave] is not None:
            mapa[clave] = cambios[clave]
    if "fps" in cambios and cambios["fps"] is not None:
        mapa["fps y duración"] = cambios["fps"]
    lineas = cuerpo.splitlines() if cuerpo else []
    vistas = set()
    nuevas = []
    for linea in lineas:
        encontrado = _CAMPO.match(linea)
        if not encontrado:
            nuevas.append(linea)
            continue
        clave = encontrado.group(2).strip().lower()
        if clave in mapa:
            vistas.add(clave)
            nuevas.append("%s%s: %s" % (encontrado.group(1), encontrado.group(2).strip(), mapa[clave]))
        else:
            nuevas.append(linea)
    for clave, valor in mapa.items():
        if clave not in vistas:
            nuevas.append("- %s: %s" % (clave, valor))
    doc.poner("Trabajo", "\n".join(nuevas).strip("\n"))


def _agregar_viñetas(doc: _Doc, seccion: str, entradas):
    if not entradas:
        return
    cuerpo = doc.cuerpo(seccion)
    lineas = [] if cuerpo is None else cuerpo.splitlines()
    existentes = {linea.strip() for linea in lineas}
    for entrada in entradas:
        texto = str(entrada).strip()
        if not texto:
            continue
        if not texto.startswith("- "):
            texto = "- " + texto
        if texto in existentes:
            continue
        lineas.append(texto)
        existentes.add(texto)
    doc.poner(seccion, "\n".join(lineas).strip("\n"))


def _fusionar_pinceles(doc: _Doc, nuevos: dict):
    if not nuevos:
        return
    actual = _pinceles(doc.cuerpo("Pinceles") or "")
    for rol, datos in nuevos.items():
        rol = str(rol).strip().lower()
        previo = actual.get(rol) or {"preset": "", "detalle": "", "notas": ""}
        if isinstance(datos, str):
            datos = {"preset": datos}
        for clave in ("preset", "detalle", "notas"):
            if clave in datos and datos[clave] is not None:
                previo[clave] = datos[clave]
        actual[rol] = previo
    doc.poner("Pinceles", _tabla_pinceles(actual))


def _fusionar_paleta(doc: _Doc, filas):
    if not filas:
        return
    actual = {fila["uso"].strip().lower(): fila for fila in _paleta(doc.cuerpo("Paleta") or "")}
    orden = [fila["uso"].strip().lower() for fila in _paleta(doc.cuerpo("Paleta") or "")]
    for fila in filas:
        uso = str(fila.get("uso") or "").strip()
        if not uso:
            continue
        clave = uso.lower()
        previo = actual.get(clave) or {"uso": uso, "color": "", "notas": ""}
        previo["uso"] = uso
        if fila.get("color") is not None:
            previo["color"] = fila["color"]
        if fila.get("notas") is not None:
            previo["notas"] = fila["notas"]
        if clave not in actual:
            orden.append(clave)
        actual[clave] = previo
    doc.poner("Paleta", _tabla_paleta([actual[clave] for clave in orden]))


def _aplicar(doc: _Doc, cambios: dict, master: bool):
    if cambios.get("titulo"):
        doc.titulo = str(cambios["titulo"]).strip()
    if not master:
        _actualizar_campos(doc, cambios)
    prosa = {
        "sujeto": "Identidad y sujeto" if master else "Sujeto",
        "estilo": "Estilo",
        "proporciones": "Proporciones",
        "referencias": "Referencias",
        "pendientes": "Pendientes",
        "identidad": "Identidad y sujeto",
    }
    for clave, seccion in prosa.items():
        if clave in cambios and cambios[clave] is not None:
            doc.poner(seccion, cambios[clave])
    decisiones = cambios.get("decisiones") or []
    if cambios.get("decision"):
        decisiones = list(decisiones) + [cambios["decision"]]
    _agregar_viñetas(doc, "Reglas y decisiones" if master else "Decisiones", decisiones)
    if master:
        _agregar_viñetas(doc, "Archivos vinculados", cambios.get("vinculos") or [])
    _fusionar_pinceles(doc, cambios.get("pinceles") or {})
    _fusionar_paleta(doc, cambios.get("paleta") or [])


def linea_registro(momento, comando, capas=None, respaldo=None, nota="") -> str:
    cuando = momento or datetime.now()
    capas_txt = ", ".join(str(capa) for capa in capas) if capas else "ninguna"
    respaldo_txt = str(respaldo) if respaldo else "sin respaldo"
    extra = (" " + nota.strip()) if nota and nota.strip() else ""
    return "- %s — `%s`:%s capas %s, respaldo %s." % (
        cuando.strftime("%Y-%m-%d %H:%M"),
        comando,
        extra,
        capas_txt,
        respaldo_txt,
    )


def guardar_ajustes_etapa(ruta, comando, ajustes=None, pinceles=None, workspace=None) -> dict:
    """Anota en `## Etapas` o en `## Pinceles` un parámetro que el prompt acaba de fijar.

    No borra filas ni decisiones. Solo completa la fila de este comando.
    """
    workspace = workspace or workspace_actual()
    path = exigir_design(ruta, workspace)
    if not path.is_file():
        raise ErrorDiseno("No existe %s." % path.name)
    if es_master(path):
        raise ErrorDiseno("Los ajustes de una etapa se guardan en el .design.md del trabajo.")
    ajustes = {clave: valor for clave, valor in dict(ajustes or {}).items() if _lleno(valor)}
    pinceles = dict(pinceles or {})
    if not ajustes and not pinceles:
        return leer(path, workspace)
    doc = parsear(path.read_text(encoding="utf-8"))
    if ajustes:
        actual = _etapas(doc.cuerpo("Etapas") or "")
        fila = dict(actual.get(comando) or {})
        for clave in ("capa", "trazo", "rol", "presion"):
            if clave in ajustes:
                fila[clave] = str(ajustes[clave])
        actual[comando] = fila
        doc.poner_antes("Etapas", _tabla_etapas(actual), "Registro")
    if pinceles:
        _fusionar_pinceles(doc, pinceles)
    path.write_text(serializar(doc), encoding="utf-8")
    return leer(path, workspace)


def registrar_accion(ruta, comando, capas=None, respaldo=None, nota="", momento=None, workspace=None) -> dict:
    """Añade una línea a `## Registro` sin tocar `## Decisiones`."""
    workspace = workspace or workspace_actual()
    path = exigir_design(ruta, workspace)
    if not path.is_file():
        raise ErrorDiseno("No existe %s. Créalo antes de registrar la acción." % path.name)
    if es_master(path):
        raise ErrorDiseno("El registro de acciones vive en el .design.md del trabajo, no en el master.")
    doc = parsear(path.read_text(encoding="utf-8"))
    decisiones = doc.cuerpo("Decisiones")
    if doc.indice("Registro") is None:
        doc.poner("Registro", "")
    _agregar_viñetas(doc, "Registro", [linea_registro(momento, comando, capas, respaldo, nota).lstrip("- ")])
    if doc.cuerpo("Decisiones") != decisiones:
        doc.poner("Decisiones", decisiones)
    path.write_text(serializar(doc), encoding="utf-8")
    return leer(path, workspace)


def _crear_master_si_falta(ruta_master):
    """Crea el master vacío. Si ya existe, no lo toca: el trabajo solo lo enlaza."""
    if ruta_master.is_file():
        return
    doc = _plantilla_master(ruta_master.stem)
    ruta_master.parent.mkdir(parents=True, exist_ok=True)
    ruta_master.write_text(serializar(doc), encoding="utf-8")


def crear_o_actualizar(ruta, cambios=None, workspace=None, momento=None, crear_master=False) -> dict:
    """Crea el archivo o actualiza solo los campos pedidos, conservando el resto."""
    workspace = workspace or workspace_actual()
    cambios = dict(cambios or {})
    if cambios.get("paleta") is not None:
        cambios["paleta"] = normalizar_paleta(cambios["paleta"])
    path = exigir_design(ruta, workspace)
    master = es_master(path)
    if path.is_file():
        doc = parsear(path.read_text(encoding="utf-8"))
    elif master:
        doc = _plantilla_master(cambios.get("titulo") or path.stem)
    else:
        archivo = path.name[: -len(".design.md")] + ".kra"
        doc = _plantilla_trabajo(cambios.get("titulo") or archivo[: -len(".kra")], archivo)
        if "archivo" not in cambios:
            cambios["archivo"] = archivo
    _aplicar(doc, cambios, master)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(serializar(doc), encoding="utf-8")
    if not master and crear_master:
        enlace = cambios.get("master") or _campos(doc.cuerpo("Trabajo") or "").get("master")
        if enlace:
            ruta_master = _ruta_master(path, enlace)
            _crear_master_si_falta(ruta_master)
    return leer(path, workspace)


def _ruta_master(path, enlace):
    nombre = Path(str(enlace).strip())
    if not nombre.name.endswith(".design.md"):
        raise ErrorDiseno("El master tiene que ser un archivo .design.md.")
    if nombre.is_absolute():
        ruta = nombre.resolve()
    else:
        ruta = (path.parent / nombre).resolve()
    try:
        ruta.relative_to(path.parent.resolve())
    except ValueError as exc:
        raise ErrorDiseno("El master tiene que estar en la carpeta del diseño.") from exc
    return ruta


def normalizar_paleta(valor):
    """Lista de {uso, color, notas} a partir de un dict, una lista o texto «nombre: #hex»."""
    if not valor:
        return []
    if isinstance(valor, str):
        texto = valor.strip()
        if texto.startswith("[") or texto.startswith("{"):
            import json

            try:
                valor = json.loads(texto)
            except ValueError as exc:
                raise ErrorDiseno("La paleta no es JSON válido.") from exc
        else:
            valor = [parte.strip() for parte in texto.split(",") if parte.strip()]
    if isinstance(valor, dict):
        return [
            {"uso": str(nombre).strip(), "color": str(color).strip(), "notas": ""}
            for nombre, color in valor.items()
            if str(nombre).strip()
        ]
    if not isinstance(valor, list):
        raise ErrorDiseno("La paleta tiene que ser una lista o un objeto nombre → hex.")
    filas = []
    for item in valor:
        if isinstance(item, str):
            if ":" in item:
                uso, color = item.split(":", 1)
                filas.append({"uso": uso.strip(), "color": color.strip(), "notas": ""})
            elif item.strip():
                filas.append({"uso": item.strip(), "color": "", "notas": ""})
            continue
        if not isinstance(item, dict):
            raise ErrorDiseno("Cada color de la paleta tiene que ser un nombre o un objeto.")
        uso = str(item.get("uso") or item.get("nombre") or "").strip()
        if not uso:
            continue
        filas.append(
            {
                "uso": uso,
                "color": str(item.get("color") or item.get("hex") or "").strip(),
                "notas": str(item.get("notas") or "").strip(),
            }
        )
    return filas


def actualizar_capas(ruta, filas, workspace=None) -> dict:
    """Actualiza ## Capas del trabajo. No toca un master ni borra filas ajenas."""
    workspace = workspace or workspace_actual()
    path = exigir_design(ruta, workspace)
    if not path.is_file() or es_master(path):
        return leer(path, workspace) if path.is_file() else {}
    doc = parsear(path.read_text(encoding="utf-8"))
    actual = {}
    orden = []
    for celdas in _filas(doc.cuerpo("Capas") or ""):
        nombre = celdas[0].strip()
        if not nombre or nombre.lower() == "capa":
            continue
        actual[nombre] = {
            "capa": nombre,
            "tipo": celdas[1].strip() if len(celdas) > 1 else "",
            "etapa": celdas[2].strip() if len(celdas) > 2 else "",
            "creada_por": celdas[3].strip() if len(celdas) > 3 else "",
            "bloqueada": celdas[4].strip() if len(celdas) > 4 else "",
        }
        orden.append(nombre)
    for fila in filas or []:
        nombre = str(fila.get("capa") or "").strip()
        if not nombre:
            continue
        previo = actual.get(nombre) or {
            "capa": nombre,
            "tipo": "",
            "etapa": "",
            "creada_por": "",
            "bloqueada": "no",
        }
        for clave in ("tipo", "etapa", "creada_por", "bloqueada"):
            if fila.get(clave) not in (None, ""):
                previo[clave] = str(fila[clave])
        if nombre not in actual:
            orden.append(nombre)
        actual[nombre] = previo
    lineas = [
        "| capa | tipo | etapa | creada por | bloqueada |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for nombre in orden:
        fila = actual[nombre]
        lineas.append(
            "| %s | %s | %s | %s | %s |"
            % (fila["capa"], fila["tipo"], fila["etapa"], fila["creada_por"], fila["bloqueada"])
        )
    doc.poner("Capas", "\n".join(lineas))
    path.write_text(serializar(doc), encoding="utf-8")
    return leer(path, workspace)
