"""Catálogo de las 59 operaciones de la etapa 2. Sin Qt."""

NUCLEO = (
    "documento.crear",
    "documento.abrir",
    "documento.guardar",
    "documento.cerrar",
    "documento.propiedades",
    "documento.redimensionar",
    "captura.lienzo",
    "captura.capa",
    "captura.region",
    "captura.fotograma",
    "capa.crear_raster",
    "capa.crear_vector",
    "capa.crear_grupo",
    "capa.crear_filtro",
    "capa.crear_mascara",
    "capa.listar",
    "capa.seleccionar",
    "capa.renombrar",
    "capa.mover",
    "capa.opacidad",
    "capa.modo_fusion",
    "capa.visibilidad",
    "capa.bloqueo",
    "capa.duplicar",
    "capa.combinar",
    "capa.borrar",
    "pincel.listar",
    "pincel.seleccionar",
    "pincel.tamano",
    "pincel.opacidad",
    "pincel.color_frente",
    "pincel.color_fondo",
    "trazo.pintar",
    "trazo.linea",
    "forma.dibujar",
    "forma.rellenar",
    "seleccion.definir",
    "seleccion.modificar",
    "filtro.aplicar",
    "capa.transformar",
)

EXTRAS = (
    "vector.anadir",
    "vector.leer",
    "vector.modificar",
    "paleta.colores",
    "documento.guias",
    "accion.listar",
    "animacion.fps",
    "animacion.rango",
    "animacion.fotograma",
    "animacion.clave",
    "animacion.cebolla",
    "animacion.cebolla_configurar",
)

ACABADO = (
    "capa.contorno",
    "trazo.tinta",
    "capas.exportar",
    "capa.cuantizar",
    "capa.intercambiar_colores",
    "capa.paleta_usada",
    "hoja.cortar",
)

TODOS = NUCLEO + EXTRAS + ACABADO

# No modifican el .kra. Las exportaciones leen el documento y escriben PNG aparte.
LECTURAS = frozenset(
    {
        "documento.propiedades",
        "captura.lienzo",
        "captura.capa",
        "captura.region",
        "captura.fotograma",
        "capa.listar",
        "pincel.listar",
        "paleta.colores",
        "vector.leer",
        "capa.paleta_usada",
        "accion.listar",
    }
)

# Crean o abren; no hay un .kra previo que copiar.
SIN_RESPALDO = frozenset({"documento.crear", "documento.abrir"})

# Escriben archivos de salida y tienen que validar las capas de referencia.
EXPORTACIONES = frozenset({"capas.exportar", "hoja.cortar"})

EXTRA_ESCRITURAS = frozenset({"capa.referencia"})

ESCRITURAS = frozenset(metodo for metodo in TODOS if metodo not in LECTURAS | SIN_RESPALDO | EXPORTACIONES) | EXTRA_ESCRITURAS


def requiere_respaldo(metodo: str, params: dict | None = None) -> bool:
    """True si el comando puede modificar un .kra ya guardado en el workspace."""
    params = params or {}
    if metodo == "accion.listar":
        return bool(params.get("nombre"))
    return metodo in ESCRITURAS


def valida_referencias(metodo: str) -> bool:
    return metodo in EXPORTACIONES


def nombre_herramienta(metodo: str) -> str:
    return "krita_" + metodo.replace(".", "_")
