"""Especificación de las etapas de dibujo y revisión.

La usa el ciclo de cada comando y, más adelante, `/animar` y la batería de
pruebas. La capa, el trazo, el rol y la presión no quedan fijos: manda el
prompt, luego `<trabajo>.design.md`, luego el master y al final este archivo.
"""

from dataclasses import dataclass

from krita_assistant_mcp.diseno import leer, precedencia

LECTURAS_CICLO = frozenset(
    {
        "documento.propiedades",
        "captura.lienzo",
        "captura.capa",
        "captura.region",
        "capa.listar",
        "pincel.listar",
    }
)

# Métodos que ninguna etapa de dibujo puede disparar.
PROHIBIDOS = frozenset(
    {
        "capa.borrar",
        "capa.combinar",
        "capas.exportar",
        "hoja.cortar",
        "documento.cerrar",
    }
)


class ErrorEtapa(ValueError):
    """El comando no puede hacer lo que se le pidió."""


@dataclass(frozen=True)
class Etapa:
    nombre: str
    titulo: str
    descripcion: str
    hace: str
    rol: str | None
    capa_dibujo: str
    capa_animacion: str
    trazo_dibujo: str
    trazo_animacion: str
    solo_lectura: bool
    documento: str
    nunca: tuple[str, ...]
    nombre_capa: str | None
    metodos: tuple[str, ...]
    indicacion: str
    pista: str

    def como_dict(self) -> dict:
        return {
            "nombre": self.nombre,
            "titulo": self.titulo,
            "descripcion": self.descripcion,
            "hace": self.hace,
            "rol": self.rol,
            "capa": {"dibujo": self.capa_dibujo, "animacion": self.capa_animacion},
            "trazo": {"dibujo": self.trazo_dibujo, "animacion": self.trazo_animacion},
            "solo_lectura": self.solo_lectura,
            "documento": self.documento,
            "nunca": list(self.nunca),
            "nombre_capa": self.nombre_capa,
            "metodos": list(self.metodos),
        }


def _etapa(**datos) -> Etapa:
    return Etapa(**datos)


ETAPAS = (
    _etapa(
        nombre="idea",
        titulo="Idea",
        descripcion="Crea o actualiza el .design.md y, solo si se pide, el lienzo y los grupos base.",
        hace="Crea o actualiza <trabajo>.design.md y enlaza o crea el master si hace falta.",
        rol=None,
        capa_dibujo="ninguna",
        capa_animacion="ninguna",
        trazo_dibujo="ninguno",
        trazo_animacion="ninguno",
        solo_lectura=False,
        documento="opcional",
        nunca=(
            "Dibujar trazos.",
            "Exportar.",
            "Sobrescribir decisiones previas del usuario.",
        ),
        nombre_capa=None,
        metodos=("documento.crear", "documento.redimensionar", "capa.crear_grupo", "capa.referencia"),
        indicacion="descripción del dibujo o animación, personaje, acción y estilo",
        pista=(
            "Pasa solo los campos que el usuario dijo en esta indicación (sujeto, estilo, "
            "proporciones, tipo, lienzo, master, decision). preparar_lienzo, grupos, ancho y alto "
            "van únicamente si pidió preparar el lienzo o los grupos. No pases puntos ni svg."
        ),
    ),
    _etapa(
        nombre="boceto",
        titulo="Boceto",
        descripcion="Dibuja masas y línea de acción en una capa raster, con un solo Ctrl+Z.",
        hace="Dibuja miniaturas, la línea de acción y las masas generales.",
        rol="boceto",
        capa_dibujo="paintlayer",
        capa_animacion="paintlayer",
        trazo_dibujo="paintPath",
        trazo_animacion="paintPath",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Entintar.",
            "Colorear.",
            "Modificar capas de lineart o de color.",
        ),
        nombre_capa="Boceto",
        metodos=("capa.crear_raster", "capa.crear_vector", "trazo.pintar", "trazo.linea", "vector.anadir"),
        indicacion="masas generales, línea de acción y encuadre",
        pista="Pasa los puntos del gesto en `puntos`. El trazo por defecto es paintPath: un solo Ctrl+Z.",
    ),
    _etapa(
        nombre="huesos",
        titulo="Huesos",
        descripcion="Crea el esqueleto guía: vector SVG en dibujo estático y raster en animación.",
        hace="Crea el esqueleto guía de la pose o la acción pedida.",
        rol="boceto",
        capa_dibujo="vector",
        capa_animacion="paintlayer",
        trazo_dibujo="svg",
        trazo_animacion="paintPath",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Dibujar anatomía final, ropa o lineart.",
            "Sobrescribir el boceto existente.",
        ),
        nombre_capa="Huesos",
        metodos=("capa.crear_vector", "capa.crear_raster", "vector.anadir", "trazo.pintar", "trazo.linea"),
        indicacion="pose, acción, proporciones o sujeto",
        pista=(
            "En dibujo estático pasa `svg` con formas editables. En animación pasa `puntos`. "
            "No reutilices la capa Boceto."
        ),
    ),
    _etapa(
        nombre="volumenes",
        titulo="Volúmenes",
        descripcion="Construye el maniquí sobre los huesos, en vector si el dibujo es estático.",
        hace="Construye volúmenes básicos sobre los huesos para fijar perspectiva y peso.",
        rol="boceto",
        capa_dibujo="vector",
        capa_animacion="paintlayer",
        trazo_dibujo="svg",
        trazo_animacion="paintPath",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Pasar a lineart.",
            "Aplicar color.",
            "Borrar la capa de huesos.",
        ),
        nombre_capa="Volumenes",
        metodos=("capa.crear_vector", "capa.crear_raster", "vector.anadir", "trazo.pintar", "trazo.linea"),
        indicacion="maniquí, cajas, cilindros y perspectiva",
        pista="Dibuja el maniquí en la capa Volumenes. No borres Huesos ni pases a lineart.",
    ),
    _etapa(
        nombre="lineart",
        titulo="Lineart",
        descripcion="Traza la línea limpia con tinta y presión variable, sin borrar las guías.",
        hace="Traza la línea limpia siguiendo el boceto o los volúmenes.",
        rol="tinta",
        capa_dibujo="paintlayer",
        capa_animacion="paintlayer",
        trazo_dibujo="paintLine",
        trazo_animacion="paintLine",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Aplicar color o sombras.",
            "Borrar las capas guía.",
        ),
        nombre_capa="Lineart",
        metodos=("capa.crear_raster", "capa.crear_vector", "trazo.linea", "trazo.pintar", "vector.anadir"),
        indicacion="grosor, estilo de tinta y zonas a limpiar",
        pista=(
            "Pasa `puntos` con presión variable [x, y, presión]. Si el usuario pide un trazo uniforme, "
            "usa trazo paintPath. Si pide curvas editables, pasa `svg`."
        ),
    ),
    _etapa(
        nombre="color",
        titulo="Color",
        descripcion="Crea capas de color base debajo del lineart, sin sombras ni textura.",
        hace="Crea capas separadas de colores base limpios debajo del lineart.",
        rol="relleno",
        capa_dibujo="paintlayer",
        capa_animacion="paintlayer",
        trazo_dibujo="relleno",
        trazo_animacion="relleno",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Sombrear.",
            "Añadir texturas.",
            "Pintar sobre la capa de lineart.",
        ),
        nombre_capa="Color",
        metodos=(
            "capa.crear_raster",
            "capa.crear_vector",
            "forma.rellenar",
            "trazo.pintar",
            "trazo.linea",
            "vector.anadir",
            "capa.mover",
        ),
        indicacion="paleta o zonas de color base",
        pista="Pasa `color` (#RRGGBB) o `zonas`. Cada zona queda en su capa, debajo de Lineart.",
    ),
    _etapa(
        nombre="sombras",
        titulo="Sombras",
        descripcion="Añade luces y sombras en una capa recortada, sin tocar el color ni la línea.",
        hace="Añade luces y sombras en una capa propia, recortada o con modo de fusión.",
        rol="sombra",
        capa_dibujo="paintlayer",
        capa_animacion="paintlayer",
        trazo_dibujo="paintLine",
        trazo_animacion="paintLine",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Modificar los colores base directamente.",
            "Tocar el lineart.",
        ),
        nombre_capa="Sombras",
        metodos=(
            "capa.crear_raster",
            "capa.crear_vector",
            "trazo.linea",
            "trazo.pintar",
            "vector.anadir",
            "capa.mover",
            "capa.modo_fusion",
        ),
        indicacion="dirección de luz, ambiente y estilo cel o suave",
        pista=(
            "Pasa `puntos` en la capa Sombras. El estilo suave usa paintLine y multiply; "
            "el cel, paintPath. No pintes en Color ni en Lineart."
        ),
    ),
    _etapa(
        nombre="detalles",
        titulo="Detalles",
        descripcion="Añade textura y acabado con presión, sin cambiar la pose ni la composición.",
        hace="Agrega textura, reflejos, bordes y acabado sobre las capas previas.",
        rol="detalle",
        capa_dibujo="paintlayer",
        capa_animacion="paintlayer",
        trazo_dibujo="paintLine",
        trazo_animacion="paintLine",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Cambiar la composición.",
            "Cambiar la pose o la anatomía base.",
        ),
        nombre_capa="Detalles",
        metodos=("capa.crear_raster", "capa.crear_vector", "trazo.linea", "trazo.pintar", "vector.anadir"),
        indicacion="texturas, realismo, reflejos y acabado",
        pista="Pasa `puntos` con presión en la capa Detalles. No muevas las capas de la pose.",
    ),
    _etapa(
        nombre="revisar",
        titulo="Revisar",
        descripcion="Solo lectura: captura el lienzo y contrasta lo que se ve con el .design.md.",
        hace="Toma capturas del lienzo o de las capas y prepara el contraste con el .design.md.",
        rol=None,
        capa_dibujo="ninguna",
        capa_animacion="ninguna",
        trazo_dibujo="ninguno",
        trazo_animacion="ninguno",
        solo_lectura=True,
        documento="nunca",
        nunca=(
            "Dibujar.",
            "Mover capas.",
            "Modificar el .kra.",
            "Disparar un respaldo.",
        ),
        nombre_capa=None,
        metodos=(),
        indicacion="anatomía, silueta, arcos o consistencia con el diseño",
        pista=(
            "No pases puntos, svg, color ni zonas: el servidor los rechaza. "
            "Pasa `capas_captura` solo si hay que ver una capa concreta. "
            "Con la respuesta, enumera hallazgos: qué se ve y qué dice el diseño."
        ),
    ),
)

ETAPAS_POR_NOMBRE = {etapa.nombre: etapa for etapa in ETAPAS}

# Capas de etapas anteriores que este comando no puede pintar.
ANTERIORES = {
    "idea": (),
    "boceto": (),
    "huesos": ("Boceto",),
    "volumenes": ("Boceto", "Huesos"),
    "lineart": ("Boceto", "Huesos", "Volumenes"),
    "color": ("Boceto", "Huesos", "Volumenes", "Lineart"),
    "sombras": ("Boceto", "Huesos", "Volumenes", "Lineart", "Color"),
    "detalles": ("Boceto", "Huesos", "Volumenes", "Lineart", "Color", "Sombras"),
    "revisar": (),
}

TRAZOS_RASTER = frozenset({"paintPath", "paintLine", "relleno"})


def especificacion(comando: str | None = None):
    """La ficha de una etapa, o la de las nueve si no se nombra ninguna."""
    if comando is None:
        return [etapa.como_dict() for etapa in ETAPAS]
    return obtener(comando).como_dict()


def obtener(comando: str) -> Etapa:
    return ETAPAS_POR_NOMBRE[nombre_etapa(comando)]


def nombre_etapa(comando: str) -> str:
    texto = str(comando or "").strip().lower().lstrip("/")
    for origen, destino in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u")):
        texto = texto.replace(origen, destino)
    if texto not in ETAPAS_POR_NOMBRE:
        conocidas = ", ".join("/%s" % etapa.nombre for etapa in ETAPAS)
        raise ErrorEtapa("Comando desconocido: %s. En esta etapa están %s." % (comando, conocidas))
    return texto


def permitido(comando: str, metodo: str) -> bool:
    """True si esta etapa puede llamar a ese método de Krita."""
    etapa = obtener(comando)
    if metodo in PROHIBIDOS:
        return False
    if etapa.solo_lectura:
        return metodo in LECTURAS_CICLO
    return metodo in LECTURAS_CICLO or metodo in etapa.metodos


def modo_de(tipo) -> str:
    texto = str(tipo or "").strip().lower().replace("á", "a").replace("ó", "o")
    if "anim" in texto:
        return "animacion"
    return "dibujo"


def normalizar_capa(valor):
    if valor is None:
        return None
    texto = " ".join(str(valor).strip().lower().replace("á", "a").split())
    if texto == "":
        return None
    if texto in {"ninguna", "n/a", "na", "sin capa"}:
        return "ninguna"
    if "paint" in texto or "raster" in texto:
        return "paintlayer"
    if "vector" in texto or texto == "svg":
        return "vector"
    raise ErrorEtapa("Tipo de capa desconocido: %s. Usa paintlayer, vector o ninguna." % valor)


def normalizar_trazo(valor):
    if valor is None:
        return None
    texto = " ".join(str(valor).strip().lower().replace("á", "a").split())
    if texto == "":
        return None
    compacto = texto.replace(" ", "")
    if texto in {"ninguno", "n/a", "na"}:
        return "ninguno"
    if compacto in {"paintpath", "path"} or "paintpath" in compacto:
        return "paintPath"
    if compacto in {"paintline", "linea", "presion", "presionvariable"} or "paintline" in compacto:
        return "paintLine"
    if texto in {"svg", "formas svg", "formas"}:
        return "svg"
    if texto in {"relleno", "fill"}:
        return "relleno"
    raise ErrorEtapa(
        "Trazo desconocido: %s. Usa paintPath, paintLine, svg, relleno o ninguno." % valor
    )


def normalizar_presion(valor):
    if valor is None:
        return None
    if isinstance(valor, bool):
        return valor
    texto = str(valor).strip().lower().replace("á", "a")
    if texto == "":
        return None
    if texto in {"1", "si", "true", "yes", "con", "variable"}:
        return True
    if texto in {"0", "no", "false", "sin"}:
        return False
    raise ErrorEtapa("Presión desconocida: %s. Usa sí o no." % valor)


def _fila(vista, comando) -> dict:
    if not vista:
        return {}
    return dict((vista.get("etapas") or {}).get(comando) or {})


def _prosa(vista, nombre) -> str:
    return str(((vista or {}).get("textos") or {}).get(nombre) or "").strip()


def _preset_diseno(trabajo, rol):
    if not trabajo or not rol:
        return None
    efectivo = ((trabajo.get("efectivo") or {}).get("pinceles") or {}).get(rol) or {}
    if efectivo.get("preset"):
        return efectivo.get("preset")
    return ((trabajo.get("pinceles") or {}).get(rol) or {}).get("preset")


def _estilo_base(trabajo, maestro) -> str:
    efectivo = (trabajo or {}).get("efectivo") or {}
    if efectivo.get("estilo") and _lleno_texto((efectivo.get("estilo") or {}).get("valor")):
        return str(efectivo["estilo"]["valor"]).strip()
    propio = _prosa(trabajo, "Estilo")
    if propio:
        return propio
    return _prosa(maestro, "Estilo")


def _lleno_texto(valor) -> bool:
    return isinstance(valor, str) and valor.strip() != ""


def _capa_para(etapa: Etapa, modo: str) -> str:
    return etapa.capa_dibujo if modo == "dibujo" else etapa.capa_animacion


def _trazo_para(etapa: Etapa, modo: str) -> str:
    return etapa.trazo_dibujo if modo == "dibujo" else etapa.trazo_animacion


def _trazo_raster(etapa: Etapa) -> str:
    for candidato in (etapa.trazo_animacion, etapa.trazo_dibujo):
        if candidato in TRAZOS_RASTER:
            return candidato
    return "paintPath"


def resolver(
    comando,
    *,
    tipo=None,
    capa=None,
    trazo=None,
    rol=None,
    preset=None,
    presion=None,
    estilo=None,
    nombre_capa=None,
    trabajo=None,
    master=None,
    ruta=None,
    workspace=None,
) -> dict:
    """Resuelve capa, trazo, rol y presión de una etapa.

    `trabajo` puede ser la vista que devuelve `leer` o nada. Con `ruta`, se lee
    el `.design.md` y su master.
    """
    etapa = obtener(comando)
    if ruta is not None and trabajo is None:
        trabajo = leer(ruta, workspace)
    if master is None and trabajo is not None:
        master = trabajo.get("maestro") or {}
    maestro = master or {}
    fila_trabajo = _fila(trabajo, etapa.nombre)
    fila_master = _fila(maestro, etapa.nombre)

    capa_prompt = normalizar_capa(capa)
    trazo_prompt = normalizar_trazo(trazo)
    presion_prompt = normalizar_presion(presion)
    rol_pedido = str(rol).strip().lower() if rol and str(rol).strip() else None
    preset_pedido = str(preset).strip() if preset and str(preset).strip() else None
    if etapa.nombre in {"idea", "revisar"} and any(
        valor is not None for valor in (capa_prompt, trazo_prompt, presion_prompt, rol_pedido, preset_pedido)
    ):
        raise ErrorEtapa("/%s no acepta capa, trazo, presión ni pincel." % etapa.nombre)
    if trazo_prompt == "paintPath" and presion_prompt is True:
        raise ErrorEtapa(
            "El prompt pide paintPath y también presión. paintPath es un trazo uniforme; paintLine lleva la presión."
        )
    if trazo_prompt == "paintLine" and presion_prompt is False:
        raise ErrorEtapa(
            "El prompt pide paintLine y también quitar la presión. Usa trazo paintPath para un Ctrl+Z limpio."
        )

    tipo_resuelto, origen_tipo = precedencia(
        tipo,
        ((trabajo or {}).get("campos") or {}).get("tipo"),
        (maestro.get("campos") or {}).get("tipo"),
        "dibujo",
    )
    modo = modo_de(tipo_resuelto)
    capa_res, origen_capa = precedencia(
        capa_prompt,
        normalizar_capa(fila_trabajo.get("capa")),
        normalizar_capa(fila_master.get("capa")),
        None,
    )
    trazo_res, origen_trazo = precedencia(
        trazo_prompt,
        normalizar_trazo(fila_trabajo.get("trazo")),
        normalizar_trazo(fila_master.get("trazo")),
        None,
    )
    presion_res, origen_presion = precedencia(
        presion_prompt,
        normalizar_presion(fila_trabajo.get("presion")),
        normalizar_presion(fila_master.get("presion")),
        None,
    )
    if capa_res is None:
        capa_res, origen_capa = _capa_para(etapa, modo), "defecto"
    if trazo_res is None and presion_res is not None and capa_res == "paintlayer":
        trazo_res = "paintLine" if presion_res else "paintPath"
        origen_trazo = origen_presion
    if trazo_res is None:
        if origen_capa == "defecto":
            trazo_res, origen_trazo = _trazo_para(etapa, modo), "defecto"
        elif capa_res == "vector":
            trazo_res, origen_trazo = "svg", origen_capa
        elif capa_res == "paintlayer":
            trazo_res, origen_trazo = _trazo_raster(etapa), origen_capa
        else:
            trazo_res, origen_trazo = "ninguno", "defecto"

    if not _compatibles(capa_res, trazo_res):
        capa_res, origen_capa, trazo_res, origen_trazo = _desempatar(
            etapa, capa_res, origen_capa, trazo_res, origen_trazo
        )

    estilo_res, origen_estilo = precedencia(estilo, _estilo_base(trabajo, maestro), None, "")
    if (
        etapa.nombre == "sombras"
        and origen_trazo == "defecto"
        and "cel" in str(estilo_res).lower()
        and capa_res == "paintlayer"
    ):
        trazo_res, origen_trazo = "paintPath", origen_estilo if origen_estilo != "defecto" else "defecto"

    rol_res, origen_rol = precedencia(
        rol_pedido,
        (fila_trabajo.get("rol") or "").strip().lower() or None,
        (fila_master.get("rol") or "").strip().lower() or None,
        etapa.rol,
    )
    preset_res, origen_preset = precedencia(preset_pedido, _preset_diseno(trabajo, rol_res), None, None)
    if nombre_capa and str(nombre_capa).strip():
        capa_nombre, origen_nombre = str(nombre_capa).strip(), "prompt"
    else:
        capa_nombre, origen_nombre = etapa.nombre_capa, "defecto"

    return {
        "comando": etapa.nombre,
        "titulo": etapa.titulo,
        "hace": etapa.hace,
        "modo": modo,
        "tipo": tipo_resuelto,
        "origen_tipo": origen_tipo,
        "capa": capa_res,
        "origen_capa": origen_capa,
        "trazo": trazo_res,
        "origen_trazo": origen_trazo,
        "presion": trazo_res == "paintLine",
        "origen_presion": origen_presion if presion_res is not None else origen_trazo,
        "rol": rol_res,
        "origen_rol": origen_rol,
        "preset": preset_res,
        "origen_preset": origen_preset,
        "nombre_capa": capa_nombre,
        "origen_nombre": origen_nombre,
        "solo_lectura": etapa.solo_lectura,
        "documento": etapa.documento,
        "nunca": list(etapa.nunca),
        "estilo": estilo_res,
        "origen_estilo": origen_estilo,
        "metodos": list(etapa.metodos),
    }


_RANGO = {"prompt": 3, "trabajo": 2, "master": 1, "defecto": 0}


def _desempatar(etapa, capa, origen_capa, trazo, origen_trazo):
    """Si capa y trazo no coinciden, gana el que viene de más arriba en la precedencia."""
    rango_capa = _RANGO.get(origen_capa, 0)
    rango_trazo = _RANGO.get(origen_trazo, 0)
    if rango_capa == rango_trazo and origen_capa != "defecto":
        raise ErrorEtapa(
            "La capa %s y el trazo %s no van juntos. Raster usa paintPath, paintLine o relleno; vector usa SVG."
            % (capa, trazo)
        )
    if rango_capa >= rango_trazo:
        if capa == "vector":
            return capa, origen_capa, "svg", origen_capa
        if capa == "paintlayer":
            return capa, origen_capa, _trazo_raster(etapa), origen_capa
        return capa, origen_capa, "ninguno", origen_capa
    if trazo == "svg":
        return "vector", origen_trazo, trazo, origen_trazo
    if trazo in TRAZOS_RASTER:
        return "paintlayer", origen_trazo, trazo, origen_trazo
    return "ninguna", origen_trazo, "ninguno", origen_trazo


def _compatibles(capa, trazo) -> bool:
    if trazo in (None, "ninguno"):
        return capa in (None, "ninguna")
    if trazo == "svg":
        return capa == "vector"
    if trazo in TRAZOS_RASTER:
        return capa == "paintlayer"
    return False


def render_prompt(etapa: Etapa, indicacion: str) -> str:
    """Texto que el cliente MCP inyecta al invocar el prompt."""
    ficha = etapa.como_dict()
    lineas = [
        "Eres el asistente de dibujo dentro de Krita. El usuario pide /%s: %s."
        % (etapa.nombre, indicacion),
        "",
        ficha["hace"],
        "Capa por defecto: %s en dibujo estático; %s en animación."
        % (_capa_legible(etapa.capa_dibujo), _capa_legible(etapa.capa_animacion)),
        "Trazo por defecto: %s en dibujo estático; %s en animación."
        % (_trazo_legible(etapa.trazo_dibujo), _trazo_legible(etapa.trazo_animacion)),
        "Rol de pincel: %s." % (etapa.rol or "ninguno"),
        "",
        "Nunca en esta etapa:",
    ]
    lineas.extend("- %s" % frase for frase in etapa.nunca)
    lineas.extend(
        [
            "- Generar imágenes. El resultado, cuando lo hay, son trazos y capas editables.",
            "- Tocar una capa «referencia:». Esas capas se quedan bloqueadas y ocultas.",
            "",
            "Manda la instrucción de este prompt, luego `<trabajo>.design.md`, luego el master "
            "enlazado y al final el valor por defecto. El tipo de capa, la presión, el trazo y el "
            "pincel se cambian con los argumentos de la herramienta o con `## Etapas` y `## Pinceles` "
            "del diseño; no los fuerces si el usuario ya los fijó.",
            "",
            etapa.pista,
            "",
        ]
    )
    if etapa.solo_lectura:
        lineas.extend(
            [
                "Llama a etapa_ejecutar con comando «revisar». Es estrictamente solo lectura.",
                "Lee el master y `<trabajo>.design.md` si existen.",
                "Toma krita_capturar_lienzo del documento y, si hace falta, de las capas pedidas.",
                "No llames a krita_pintar_trazo, no muevas capas, no modifiques el .kra y no pidas un respaldo.",
                "Responde hallazgos concretos: qué se ve en la captura frente a qué dice el .design.md.",
            ]
        )
    elif etapa.nombre == "idea":
        lineas.extend(
            [
                "Llama a etapa_ejecutar con comando «idea».",
                "Ella crea o actualiza `<trabajo>.design.md` sin borrar `## Decisiones` ni el texto que el usuario escribió.",
                "Si nombras un master, lo enlaza o lo crea (`master-<nombre>.design.md`).",
                "Solo si el usuario pidió preparar el lienzo o los grupos, la herramienta respalda el .kra, "
                "hace krita_capturar_lienzo antes, crea esos grupos y vuelve a capturar.",
                "No dibuja trazos y no exporta.",
                "Al terminar anota la acción en `## Registro`.",
            ]
        )
    else:
        lineas.extend(
            [
                "Llama a etapa_ejecutar con comando «%s». No pintes por tu cuenta." % etapa.nombre,
                "La herramienta sigue este ciclo, en este orden:",
                "1. Lee el master enlazado y `<trabajo>.design.md`.",
                "2. Respalda el .kra en `.krita-backups/` antes de modificar el documento.",
                "3. krita_capturar_lienzo antes de pintar.",
                "4. Crea o reutiliza la capa de esta etapa, resuelve el rol de pincel y pinta "
                "con el trazo resuelto (paintPath es la operación de krita_pintar_trazo, un solo Ctrl+Z; "
                "paintLine lleva presión y se deshace de un golpe).",
                "5. krita_capturar_lienzo después de pintar.",
                "6. Anota la acción en `## Registro`: comando, capas, respaldo y el parámetro que el prompt haya fijado.",
                "No llames aparte a krita_pintar_trazo ni a krita_trazo_linea: un segundo trazo duplicaría el respaldo.",
                "Si el resultado no corresponde, krita_deshacer revierte el ciclo y corrige con otra llamada a etapa_ejecutar.",
            ]
        )
    return "\n".join(lineas) + "\n"


def _capa_legible(capa: str) -> str:
    return {
        "ninguna": "ninguna (no dibuja)",
        "paintlayer": "raster (paintlayer)",
        "vector": "vector SVG",
    }.get(capa, capa)


def _trazo_legible(trazo: str) -> str:
    return {
        "ninguno": "ninguno",
        "paintPath": "paintPath (un Ctrl+Z limpio)",
        "paintLine": "paintLine con presión variable",
        "svg": "formas SVG",
        "relleno": "relleno",
    }.get(trazo, trazo)


def _construir_prompt(etapa: Etapa):
    def _prompt(indicacion: str = etapa.indicacion) -> str:
        return render_prompt(etapa, indicacion)

    _prompt.__name__ = etapa.nombre
    _prompt.__doc__ = etapa.descripcion
    return _prompt


def registrar_prompts(mcp) -> None:
    """Registra los nueve prompts. El nombre es el del comando, sin barra."""
    for etapa in ETAPAS:
        mcp.prompt(name=etapa.nombre, title=etapa.titulo, description=etapa.descripcion)(_construir_prompt(etapa))
