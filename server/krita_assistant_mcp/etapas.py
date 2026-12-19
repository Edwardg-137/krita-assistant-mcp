"""Especificación de las 15 etapas de la v1.

La usan el ciclo de cada comando, `/animar` y `/exportar`. La capa, el trazo,
el rol, la presión, el fps y el ritmo no quedan fijos: manda el prompt, luego
`<trabajo>.design.md`, luego el master y al final este archivo.
"""

import unicodedata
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
    trazo_opcional: bool = False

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
        metodos=("capa.crear_raster", "capa.crear_vector", "trazo.pintar", "trazo.linea", "trazo.lote", "forma.poligono", "vector.anadir"),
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
            "En un personaje humano pasa `anatomia` (o el sujeto) y el servidor arma el rig completo: "
            "línea de acción, canon en cabezas, cráneo con eje facial, cejas y mandíbula, "
            "cervical, dorsal y lumbar, hombros y clavículas, cadera en contrapposto, caja torácica, "
            "pelvis, articulaciones de brazos y piernas con pies en el suelo, y el eje del prop. "
            "También puedes pasar ese `svg`. En animación pasa `puntos`. No reutilices la capa Boceto."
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
        pista=(
            "Sobre el rig, construye volúmenes sólidos: cilindros de brazos y piernas con elipse de perspectiva, "
            "bloque de torso, pectorales y deltoides, bloque pélvico, masa de cabello y masa de ropa. "
            "Pasa `anatomia` para generarlos, o el `svg`. No borres Huesos ni pases a lineart."
        ),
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
        metodos=("capa.crear_raster", "capa.crear_vector", "trazo.linea", "trazo.pintar", "trazo.lote", "forma.poligono", "vector.anadir"),
        indicacion="grosor, estilo de tinta y zonas a limpiar",
        pista=(
            "Pasa `puntos` con presión variable [x, y, presión], o `trazos` para un lote. "
            "`curva: true` suaviza con Catmull-Rom; también valen chaikin y bezier. "
            "`presion: taper` entra y sale en punta, como la tinta de Hades o Hollow Knight. "
            "Si el usuario pide un trazo uniforme, usa paintPath. Si pide curvas editables, pasa `svg`."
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
            "forma.poligono",
            "trazo.pintar",
            "trazo.linea",
            "trazo.lote",
            "vector.anadir",
            "capa.mover",
        ),
        indicacion="paleta o zonas de color base",
        pista=(
            "Pasa `color` (#RRGGBB), `zonas` o `trazos` con `tipo: poligono` para siluetas rellenas. "
            "La primera zona queda justo bajo Lineart. Las siguientes quedan debajo de la anterior, "
            "así el color nuevo no tapa al viejo. Una zona de luz (`orden: encima` o nombre con luz/rim) "
            "queda bajo Lineart y encima del color base."
        ),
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
            "trazo.lote",
            "forma.poligono",
            "vector.anadir",
            "capa.mover",
            "capa.modo_fusion",
        ),
        indicacion="dirección de luz, ambiente y estilo cel o suave",
        pista=(
            "Pasa `puntos` o un lote `trazos` con polígonos de sombra dura. "
            "La capa queda bajo Lineart y no sube sobre otras capas de color por accidente. "
            "El estilo suave usa paintLine y multiply; el cel, paintPath y modo normal. "
            "No pintes en Color ni en Lineart."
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
        metodos=("capa.crear_raster", "capa.crear_vector", "trazo.linea", "trazo.pintar", "trazo.lote", "forma.poligono", "vector.anadir"),
        indicacion="texturas, realismo, reflejos y acabado",
        pista="Pasa `puntos` con presión en la capa Detalles. No muevas las capas de la pose.",
    ),
    _etapa(
        nombre="poses-clave",
        titulo="Poses clave",
        descripcion="Dibuja extremos y breakdowns en una capa raster animada y activa el papel cebolla.",
        hace="Dibuja los fotogramas clave (extremos y breakdowns) en la línea de tiempo y activa el papel cebolla.",
        rol="boceto",
        capa_dibujo="paintlayer",
        capa_animacion="paintlayer",
        trazo_dibujo="paintPath",
        trazo_animacion="paintPath",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Rellenar intermedios.",
            "Limpiar la tinta final.",
            "Exportar.",
        ),
        nombre_capa="Poses clave",
        metodos=(
            "capa.crear_raster",
            "trazo.pintar",
            "trazo.linea",
            "trazo.lote",
            "forma.poligono",
            "animacion.fps",
            "animacion.rango",
            "animacion.fotograma",
            "animacion.clave",
            "animacion.cebolla",
            "animacion.cebolla_configurar",
        ),
        indicacion="acción, extremos, breakdowns y, si hace falta, fps o duración",
        pista=(
            "Pasa `fotogramas` con el número de fotograma y los puntos de cada extremo o breakdown. "
            "El trazo por defecto es paintPath. No rellenes los huecos entre claves, no limpies tinta y no exportes. "
            "El fps y la duración salen del prompt o del .design.md: si no vienen, no inventes un valor."
        ),
    ),
    _etapa(
        nombre="transicion",
        titulo="Transición",
        descripcion="Dibuja los intermedios o prepara esqueletos, papel cebolla y espacio en la línea de tiempo.",
        hace="Dibuja los intermedios trazo a trazo o deja el terreno listo para que los dibuje el usuario.",
        rol="boceto",
        capa_dibujo="paintlayer",
        capa_animacion="paintlayer",
        trazo_dibujo="paintPath",
        trazo_animacion="paintPath",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Alterar las poses clave aprobadas sin pedirlo.",
        ),
        nombre_capa="Transicion",
        metodos=(
            "capa.crear_raster",
            "trazo.pintar",
            "trazo.linea",
            "trazo.lote",
            "forma.poligono",
            "animacion.fps",
            "animacion.rango",
            "animacion.fotograma",
            "animacion.clave",
            "animacion.cebolla",
            "animacion.cebolla_configurar",
        ),
        indicacion="fotogramas de origen y destino, y si hay que dibujar los intermedios o solo prepararlos",
        pista=(
            "Con modo preparar (o si la indicación pide preparar el terreno) inserta claves vacías o esqueletos, "
            "activa el papel cebolla y abre espacio en la línea de tiempo, sin tinta final. "
            "Con modo dibujar, pinta los intermedios con paintPath, o con paintLine si el prompt pide presión. "
            "Pasa `claves` con los fotogramas ya aprobados. Sin `alterar_claves`, esos fotogramas no se tocan."
        ),
    ),
    _etapa(
        nombre="timing",
        titulo="Timing",
        descripcion="Ajusta exposición, duración y espaciado. Solo pinta si el prompt pide smears.",
        hace="Ajusta la exposición, la duración y el espaciado de los fotogramas, y los smears si se piden.",
        rol=None,
        capa_dibujo="paintlayer",
        capa_animacion="paintlayer",
        trazo_dibujo="ninguno",
        trazo_animacion="ninguno",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Redibujar poses.",
            "Borrar fotogramas clave sin respaldo.",
        ),
        nombre_capa="Poses clave",
        metodos=(
            "capa.crear_raster",
            "trazo.pintar",
            "trazo.linea",
            "trazo.lote",
            "forma.poligono",
            "animacion.fps",
            "animacion.rango",
            "animacion.fotograma",
            "animacion.clave",
        ),
        indicacion="ritmo en 1s o en 2s, pausas, aceleración, frenado o fps",
        pista=(
            "Pasa `ritmo` (1s, 2s), `pausas`, `aceleracion`, `frenado` o `fps`. "
            "No impongas 24 fps ni otro valor si el prompt o el .design.md no lo dicen. "
            "Los smears van en `smears` y solo entonces hay trazo nuevo. "
            "`borrar_claves` exige que el respaldo del .kra ya exista."
        ),
        trazo_opcional=True,
    ),
    _etapa(
        nombre="limpieza",
        titulo="Limpieza",
        descripcion="Pasa cada fotograma a una capa raster animada nueva, con tinta y presión.",
        hace="Une y limpia los trazos de cada fotograma en una capa de tinta nueva.",
        rol="tinta",
        capa_dibujo="paintlayer",
        capa_animacion="paintlayer",
        trazo_dibujo="paintLine",
        trazo_animacion="paintLine",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Borrar las capas de boceto o de poses clave.",
        ),
        nombre_capa="Limpieza",
        metodos=(
            "capa.crear_raster",
            "trazo.pintar",
            "trazo.linea",
            "trazo.lote",
            "forma.poligono",
            "animacion.fps",
            "animacion.rango",
            "animacion.fotograma",
            "animacion.clave",
        ),
        indicacion="rango de fotogramas y estilo de la línea final",
        pista=(
            "Pasa `fotogramas` con los puntos ya limpios. La capa es raster, nueva, con rol tinta y paintLine. "
            "No borres Boceto, Poses clave ni Transicion."
        ),
    ),
    _etapa(
        nombre="exportar",
        titulo="Exportar",
        descripcion="Comprueba referencias y guías, y exporta PNG, spritesheet o video sin tocar el .kra.",
        hace="Verifica las capas de referencia y guía, y exporta el dibujo o la animación según el prompt.",
        rol=None,
        capa_dibujo="ninguna",
        capa_animacion="ninguna",
        trazo_dibujo="ninguno",
        trazo_animacion="ninguno",
        solo_lectura=True,
        documento="nunca",
        nunca=(
            "Exportar capas de referencia o guías.",
            "Sobrescribir el .kra.",
            "Mostrar capas ocultas.",
        ),
        nombre_capa=None,
        metodos=(),
        indicacion="formatos, rango de fotogramas y nombre de salida",
        pista=(
            "Llama a exportar_ejecutar. Si una capa referencia: o una guía marcada (prefijo guia: o etiqueta guia) "
            "está visible o desbloqueada, el servidor rechaza el trabajo. "
            "En animación, si no pides otro formato: secuencia PNG, spritesheet y MP4. "
            "En dibujo estático: PNG. JPG, WebM o GIF solo si el prompt los nombra."
        ),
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
    _etapa(
        nombre="animar",
        titulo="Animar",
        descripcion="Encadena etapas y se detiene al final de cada una hasta la aprobación en el chat.",
        hace="Abre una sesión ordenada y exige un approval_token de un solo uso entre etapas.",
        rol=None,
        capa_dibujo="ninguna",
        capa_animacion="ninguna",
        trazo_dibujo="ninguno",
        trazo_animacion="ninguno",
        solo_lectura=False,
        documento="si",
        nunca=(
            "Saltarse la pausa entre etapas.",
            "Avanzar sin la aprobación explícita del usuario.",
        ),
        nombre_capa=None,
        metodos=(),
        indicacion="lista de etapas, o el flujo completo, y la descripción de la animación",
        pista=(
            "Llama a animar_iniciar. El servidor, no solo este texto, deja la sesión en esperando_aprobacion "
            "al terminar cada etapa y devuelve un approval_token de un solo uso, la captura y el resumen. "
            "Espera a que el usuario apruebe en el chat y solo entonces llama a animar_avanzar con ese token. "
            "Un token ausente, inválido o reutilizado se rechaza. animar_estado consulta y animar_cancelar cierra."
        ),
    ),
)

ETAPAS_POR_NOMBRE = {etapa.nombre: etapa for etapa in ETAPAS}
COMANDOS = tuple(etapa.nombre for etapa in ETAPAS)

# La línea de tiempo de Krita solo guarda claves de dibujo en paintlayer.
RASTER_OBLIGATORIO = frozenset({"poses-clave", "transicion", "timing", "limpieza"})

FLUJO_ANIMACION = ("poses-clave", "transicion", "timing", "limpieza")
FLUJO_COMPLETO = (
    "idea",
    "boceto",
    "huesos",
    "volumenes",
    "lineart",
    "color",
    "sombras",
    "detalles",
    "poses-clave",
    "transicion",
    "timing",
    "limpieza",
    "exportar",
)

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
    "poses-clave": (),
    "transicion": ("Poses clave",),
    "timing": (),
    "limpieza": ("Boceto", "Poses clave", "Transicion", "Huesos", "Volumenes"),
    "exportar": (),
    "revisar": (),
    "animar": (),
}

TRAZOS_RASTER = frozenset({"paintPath", "paintLine", "relleno", "poligono"})


def especificacion(comando: str | None = None):
    """La ficha de una etapa, o la de las quince si no se nombra ninguna."""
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
    if compacto in {"poligono", "rellenoforma", "relleno_forma", "silueta"}:
        return "poligono"
    raise ErrorEtapa(
        "Trazo desconocido: %s. Usa paintPath, paintLine, svg, relleno, poligono o ninguno." % valor
    )


def _sin_acentos(texto):
    descompuesto = unicodedata.normalize("NFD", str(texto))
    return "".join(caracter for caracter in descompuesto if unicodedata.category(caracter) != "Mn")


def normalizar_presion(valor):
    """Acepta sí/si/SÍ, no/NO y booleanos. `sí` lleva í, no á."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, (int, float)):
        if valor == 1:
            return True
        if valor == 0:
            return False
        raise ErrorEtapa("Presión desconocida: %s. Usa sí, si o no." % valor)
    texto = " ".join(_sin_acentos(str(valor).strip()).casefold().split())
    if texto == "":
        return None
    if texto in {"1", "si", "true", "yes", "con", "variable", "taper"}:
        return True
    if texto in {"0", "no", "false", "sin"}:
        return False
    raise ErrorEtapa("Presión desconocida: %s. Usa sí, si o no." % valor)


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
    sin_puntos_de_linea=False,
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
    trazo_guardado = normalizar_trazo(fila_trabajo.get("trazo"))
    trazo_guardado_master = normalizar_trazo(fila_master.get("trazo"))
    presion_guardada = normalizar_presion(fila_trabajo.get("presion"))
    presion_guardada_master = normalizar_presion(fila_master.get("presion"))
    # Un relleno, o una llamada sin puntos, no hereda el paintLine de ## Etapas.
    # La presión guardada en esa fila tampoco puede volver a imponer paintLine.
    if sin_puntos_de_linea and normalizar_trazo(trazo) is None and normalizar_presion(presion) is None:
        if trazo_guardado in {"paintLine", "paintPath"}:
            trazo_guardado = None
            presion_guardada = None
        if trazo_guardado_master in {"paintLine", "paintPath"}:
            trazo_guardado_master = None
            presion_guardada_master = None

    capa_prompt = normalizar_capa(capa)
    trazo_prompt = normalizar_trazo(trazo)
    presion_prompt = normalizar_presion(presion)
    rol_pedido = str(rol).strip().lower() if rol and str(rol).strip() else None
    preset_pedido = str(preset).strip() if preset and str(preset).strip() else None
    if etapa.nombre in {"idea", "revisar", "exportar", "animar"} and any(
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
        trazo_guardado,
        trazo_guardado_master,
        None,
    )
    presion_res, origen_presion = precedencia(
        presion_prompt,
        presion_guardada,
        presion_guardada_master,
        None,
    )
    if capa_res is None:
        capa_res, origen_capa = _capa_para(etapa, modo), "defecto"
    if etapa.trazo_opcional and trazo_res is None and presion_res is None:
        trazo_res, origen_trazo = "ninguno", "defecto"
    else:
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
    if etapa.nombre in RASTER_OBLIGATORIO and capa_res != "paintlayer":
        raise ErrorEtapa(
            "En Krita la línea de tiempo solo admite fotogramas clave en capas raster (paintlayer)."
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
    if etapa.nombre == "revisar":
        lineas.extend(
            [
                "Llama a etapa_ejecutar con comando «revisar». Es estrictamente solo lectura.",
                "Lee el master y `<trabajo>.design.md` si existen.",
                "Toma krita_capturar_lienzo del documento y, si hace falta, de las capas pedidas.",
                "No llames a krita_pintar_trazo, no muevas capas, no modifiques el .kra y no pidas un respaldo.",
                "Responde hallazgos concretos: qué se ve en la captura frente a qué dice el .design.md.",
            ]
        )
    elif etapa.nombre == "exportar":
        lineas.extend(
            [
                "Llama a exportar_ejecutar. No dibujes y no cambies la visibilidad de ninguna capa.",
                "Antes de renderizar, el servidor comprueba que toda capa «referencia:» y toda guía marcada "
                "(prefijo «guia:» o etiqueta guia) esté oculta y bloqueada. Si alguna no lo está, rechaza la exportación.",
                "Esas capas no entran en el render. Las capas ocultas siguen ocultas.",
                "No sobrescribas el .kra original.",
                "En animación, si este prompt no pide otros formatos: secuencia de PNG, spritesheet con Pillow "
                "(grilla configurable y JSON con ancho, alto, columnas, filas, fps y conteo de fotogramas) y video.",
                "El video es MP4 salvo que se pida WebM o GIF. El servidor busca ffmpeg.exe en Krita 5.2+ "
                "(KRITA_FFMPEG_PATH y las rutas de instalación) o ffmpeg en el PATH.",
                "En dibujo estático el defecto es PNG a resolución completa. JPG u otro formato solo si este prompt lo pide.",
            ]
        )
    elif etapa.nombre == "animar":
        lineas.extend(
            [
                "Llama a animar_iniciar con las etapas pedidas. Sin lista, el flujo es poses-clave, transicion, timing y limpieza. "
                "Con completo, recorre el dibujo y la animación hasta exportar.",
                "La pausa no depende de que te acuerdes: al terminar cada etapa el servidor deja la sesión en esperando_aprobacion.",
                "Devuelve un approval_token de un solo uso, la captura y el resumen para que el usuario apruebe en el chat.",
                "No llames a etapa_ejecutar de la etapa siguiente mientras la sesión espera. El servidor la rechaza.",
                "Cuando el usuario apruebe, llama a animar_avanzar con ese approval_token. Un token ausente, inválido o ya usado se rechaza.",
                "animar_estado muestra la sesión. animar_cancelar la cierra. No avances por tu cuenta.",
            ]
        )
    elif etapa.nombre == "poses-clave":
        lineas.extend(
            [
                "Llama a etapa_ejecutar con comando «poses-clave». No pintes por tu cuenta.",
                "Trabaja en una capa raster animada (paintlayer). Krita no admite claves de dibujo en otro tipo de capa.",
                "Dibuja solo los extremos y los breakdowns de `fotogramas`, con paintPath salvo que el prompt pida otro trazo.",
                "Activa el papel cebolla.",
                "Respeta el fps, la duración y el ritmo del prompt o del .design.md. Si no están, no pongas un defecto fijo.",
                "No rellenes intermedios, no hagas la tinta final y no exportes.",
                "El ciclo respalda el .kra, captura antes y después, y anota ## Registro.",
            ]
        )
    elif etapa.nombre == "transicion":
        lineas.extend(
            [
                "Llama a etapa_ejecutar con comando «transicion». No pintes por tu cuenta.",
                "Si el prompt pide preparar el terreno, usa modo preparar: esqueletos intermedios, papel cebolla y espacio en la línea de tiempo.",
                "Si pide dibujar los intermedios, usa modo dibujar y píntalos trazo a trazo (paintPath, o paintLine si pide presión).",
                "Pasa en `claves` los fotogramas de poses ya aprobadas. Sin alterar_claves, el servidor no los modifica.",
                "La capa es raster y animada. No es la capa Poses clave.",
            ]
        )
    elif etapa.nombre == "timing":
        lineas.extend(
            [
                "Llama a etapa_ejecutar con comando «timing». No pintes por tu cuenta.",
                "Ajusta exposición, duración y espaciado: en 1s, en 2s, pausas, aceleración, frenado y fps.",
                "El fps y el ritmo del prompt o del .design.md mandan. No fuerces 24 fps ni otro valor que nadie pidió.",
                "Pasa `smears` solo si el usuario pidió smears. Sin eso no hay trazo nuevo.",
                "No redibujes las poses. No borres fotogramas clave si no quedó respaldo del .kra: el servidor lo rechaza.",
            ]
        )
    elif etapa.nombre == "limpieza":
        lineas.extend(
            [
                "Llama a etapa_ejecutar con comando «limpieza». No pintes por tu cuenta.",
                "Crea una capa raster animada nueva, con rol tinta, y limpia cada fotograma con paintLine y presión.",
                "No borres las capas de boceto ni las de poses clave. El servidor rechaza pintar encima de ellas o borrarlas.",
            ]
        )
    elif etapa.nombre == "idea":
        lineas.extend(
            [
                "Llama a etapa_ejecutar con comando «idea».",
                "Ella crea o actualiza `<trabajo>.design.md` sin borrar `## Decisiones` ni el texto que el usuario escribió.",
                "Si nombras un master que no existe, crea la plantilla (`master-<nombre>.design.md`). "
                "Si el master ya existe, no lo reescribe.",
                "Un `/idea` sobre el propio master no escribe `## Registro`: el registro vive en el .design.md del trabajo.",
                "Solo si el usuario pidió preparar el lienzo o los grupos, la herramienta respalda el .kra, "
                "hace krita_capturar_lienzo antes, crea esos grupos, guarda el .kra y vuelve a capturar.",
                "No dibuja trazos y no exporta.",
                "Al terminar, si el archivo es el del trabajo, anota la acción en `## Registro` y actualiza `## Capas`.",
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
                "con el trazo resuelto. Un lote va en `trazos` (una sola llamada, un solo respaldo). "
                "`curva` suaviza el contorno. Un polígono cerrado relleno usa trazo poligono.",
                "5. krita_capturar_lienzo después de pintar y guarda el .kra.",
                "6. Anota la acción en `## Registro` y actualiza `## Capas`.",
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
    """Registra los quince prompts. El nombre es el del comando, sin barra."""
    for etapa in ETAPAS:
        mcp.prompt(name=etapa.nombre, title=etapa.titulo, description=etapa.descripcion)(_construir_prompt(etapa))
