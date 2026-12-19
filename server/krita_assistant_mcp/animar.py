"""Pausa de /animar. El servidor no avanza sin un approval_token vigente.

Una sesión recorre la lista pedida (o el flujo de animación, o el flujo
completo). Al terminar cada etapa queda en `esperando_aprobacion`. Hasta que
`animar_avanzar` reciba el token de un solo uso, se rechaza la etapa siguiente
y las herramientas con las que esa etapa escribiría.
"""

import json
import secrets
from pathlib import Path

from krita_assistant_mcp.etapas import (
    FLUJO_ANIMACION,
    FLUJO_COMPLETO,
    ErrorEtapa,
    nombre_etapa,
    obtener,
)
from krita_assistant_plugin.catalogo import LECTURAS

_SESION = None


class ErrorAnimar(ValueError):
    """La sesión de /animar no deja seguir."""


class _Sesion:
    def __init__(self, etapas, indicacion):
        self.id = secrets.token_hex(8)
        self.etapas = list(etapas)
        self.indicacion = indicacion or ""
        self.indice = 0
        self.estado = "en_curso"
        self.token = None
        self.usados = set()
        self.ultimo = None
        self.archivo = None

    def etapa_actual(self):
        return self.etapas[self.indice]

    def siguiente(self):
        if self.indice + 1 < len(self.etapas):
            return self.etapas[self.indice + 1]
        return None

    def resumen(self):
        return {
            "sesion": self.id,
            "estado": self.estado,
            "etapas": list(self.etapas),
            "indice": self.indice,
            "etapa": self.etapa_actual() if self.estado != "completada" else self.etapas[-1],
            "etapa_siguiente": self.siguiente() if self.estado == "esperando_aprobacion" else None,
            "approval_token": self.token if self.estado == "esperando_aprobacion" else None,
            "indicacion": self.indicacion,
        }

    def a_disco(self):
        return {
            "id": self.id,
            "etapas": list(self.etapas),
            "indicacion": self.indicacion,
            "indice": self.indice,
            "estado": self.estado,
            "token": self.token,
            "usados": sorted(self.usados),
        }


def reiniciar_animar():
    """Deja el proceso sin sesión. Las pruebas lo usan para no filtrar estado."""
    global _SESION
    _SESION = None


def sesion_actual():
    return _SESION


def _path_sesion(ruta, workspace):
    if ruta:
        path = Path(ruta)
        if not path.is_absolute() and workspace is not None:
            path = Path(workspace) / path
        path = path.resolve()
        nombre = path.name[: -len(".design.md")] if path.name.endswith(".design.md") else path.stem
        return path.parent / ("%s.animar.json" % nombre)
    if workspace is not None:
        return Path(workspace) / "sesion.animar.json"
    return None


def _guardar_sesion(sesion):
    if sesion is None or sesion.archivo is None:
        return
    destino = Path(sesion.archivo)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(sesion.a_disco(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _cargar_si_hay(ruta, workspace):
    global _SESION
    destino = _path_sesion(ruta, workspace)
    if destino is None or not destino.is_file():
        return
    try:
        datos = json.loads(destino.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(datos, dict) or not datos.get("etapas"):
        return
    sesion = _Sesion(datos["etapas"], datos.get("indicacion"))
    sesion.id = datos.get("id") or sesion.id
    sesion.indice = int(datos.get("indice") or 0)
    sesion.estado = datos.get("estado") or "esperando_aprobacion"
    sesion.token = datos.get("token")
    sesion.usados = set(datos.get("usados") or [])
    sesion.archivo = destino
    if sesion.indice < 0 or sesion.indice >= len(sesion.etapas):
        return
    _SESION = sesion


def normalizar_flujo(etapas, completo):
    if etapas:
        if isinstance(etapas, str):
            etapas = [parte.strip() for parte in etapas.split(",") if parte.strip()]
        nombres = [nombre_etapa(item) for item in etapas]
    elif completo:
        nombres = list(FLUJO_COMPLETO)
    else:
        nombres = list(FLUJO_ANIMACION)
    if not nombres:
        raise ErrorAnimar("La sesión /animar necesita al menos una etapa.")
    if "animar" in nombres:
        raise ErrorAnimar("/animar no se incluye dentro de sí mismo.")
    return nombres


def animar_iniciar(etapas=None, completo=False, *, cliente=None, workspace=None, momento=None, **pedido):
    global _SESION
    if _SESION is None:
        _cargar_si_hay(pedido.get("ruta"), workspace)
    if _SESION is not None and _SESION.estado in {"en_curso", "esperando_aprobacion"}:
        raise ErrorAnimar(
            "Ya hay una sesión /animar en %s. Aprueba con animar_avanzar o ciérrala con animar_cancelar."
            % _SESION.estado
        )
    nombres = normalizar_flujo(etapas, completo)
    sesion = _Sesion(nombres, pedido.get("indicacion"))
    sesion.archivo = _path_sesion(pedido.get("ruta"), workspace)
    _SESION = sesion
    try:
        return _ejecutar_actual(sesion, pedido, cliente, workspace, momento)
    except Exception:
        if _SESION is sesion and sesion.estado == "en_curso":
            _SESION = None
        raise


def animar_avanzar(approval_token=None, *, cliente=None, workspace=None, momento=None, **pedido):
    if _SESION is None:
        _cargar_si_hay(pedido.get("ruta"), workspace)
    sesion = _exigir_sesion()
    _consumir_si_valido(sesion, approval_token)
    if sesion.siguiente() is None:
        sesion.usados.add(approval_token)
        sesion.token = None
        sesion.estado = "completada"
        _guardar_sesion(sesion)
        return {
            **sesion.resumen(),
            "cerrada": True,
            "resumen": "La sesión /animar quedó cerrada. No hay más etapas.",
            "captura": (sesion.ultimo or {}).get("captura_despues") or (sesion.ultimo or {}).get("capturas"),
        }
    sesion.indice += 1
    sesion.estado = "en_curso"
    try:
        return _ejecutar_actual(sesion, pedido, cliente, workspace, momento, token_previo=approval_token)
    except Exception:
        sesion.indice -= 1
        sesion.estado = "esperando_aprobacion"
        _guardar_sesion(sesion)
        raise


def animar_estado(ruta=None, workspace=None):
    if _SESION is None:
        _cargar_si_hay(ruta, workspace)
    if _SESION is None:
        return {"estado": "sin_sesion", "approval_token": None}
    return _SESION.resumen()


def animar_cancelar():
    sesion = _SESION
    if sesion is None or sesion.estado in {"completada", "cancelada"}:
        raise ErrorAnimar("No hay una sesión /animar que cancelar.")
    if sesion.token:
        sesion.usados.add(sesion.token)
    sesion.token = None
    sesion.estado = "cancelada"
    _guardar_sesion(sesion)
    return {"sesion": sesion.id, "estado": "cancelada", "approval_token": None}


def exigir_puede_ejecutar(comando=None, metodo=None):
    """Rechaza la etapa siguiente y sus escrituras mientras se espera aprobación."""
    sesion = _SESION
    if sesion is None or sesion.estado in {"completada", "cancelada", "sin_sesion"}:
        return
    if sesion.estado == "en_curso":
        raise ErrorAnimar("La sesión /animar está ejecutando «%s». Espera a que termine." % sesion.etapa_actual())
    if sesion.estado != "esperando_aprobacion":
        return
    if comando is not None:
        try:
            nombre = nombre_etapa(comando)
        except ErrorEtapa:
            nombre = str(comando)
        if nombre in sesion.etapas:
            raise ErrorAnimar(_mensaje_bloqueo(sesion, nombre))
    if metodo and metodo not in LECTURAS and metodo in _metodos_bloqueados(sesion):
        raise ErrorAnimar(_mensaje_bloqueo(sesion, metodo))


def _exigir_sesion():
    if _SESION is None or _SESION.estado in {"completada", "cancelada"}:
        raise ErrorAnimar("No hay una sesión /animar esperando aprobación.")
    return _SESION


def _consumir_si_valido(sesion, token):
    if sesion.estado != "esperando_aprobacion":
        raise ErrorAnimar("La sesión /animar no espera aprobación (estado: %s)." % sesion.estado)
    if not token or token != sesion.token or token in sesion.usados:
        raise ErrorAnimar("El approval_token no sirve: falta, no es el vigente o ya se usó.")


def _mensaje_bloqueo(sesion, que):
    siguiente = sesion.siguiente() or "el cierre"
    return (
        "La sesión /animar está en esperando_aprobacion tras «%s». "
        "No ejecuto «%s» hasta animar_avanzar con el approval_token vigente. "
        "La etapa siguiente es «%s»."
        % (sesion.etapa_actual(), que, siguiente)
    )


def _metodos_bloqueados(sesion):
    siguiente = sesion.siguiente()
    if siguiente is None:
        return frozenset()
    metodos = set(obtener(siguiente).metodos)
    if siguiente == "exportar":
        metodos.update({"capas.exportar", "hoja.cortar"})
    return frozenset(metodos)


def _ejecutar_actual(sesion, pedido, cliente, workspace, momento, token_previo=None):
    from krita_assistant_mcp.ciclo import ejecutar_etapa

    sesion.estado = "en_curso"
    resultado = ejecutar_etapa(
        sesion.etapa_actual(),
        cliente=cliente,
        workspace=workspace,
        momento=momento,
        _desde_animar=True,
        **_pedido_etapa(pedido),
    )
    if token_previo:
        sesion.usados.add(token_previo)
    sesion.token = secrets.token_urlsafe(18)
    sesion.estado = "esperando_aprobacion"
    sesion.ultimo = resultado if isinstance(resultado, dict) else {"resultado": resultado}
    if sesion.archivo is None:
        sesion.archivo = _path_sesion(pedido.get("ruta"), workspace)
    _guardar_sesion(sesion)
    captura = None
    if isinstance(resultado, dict):
        captura = resultado.get("captura_despues") or resultado.get("capturas") or resultado.get("captura_antes")
    return {
        **sesion.resumen(),
        "etapa_completada": sesion.etapa_actual(),
        "captura": captura,
        "resultado": resultado,
        "resumen": _resumen_texto(sesion, resultado),
    }


def _pedido_etapa(pedido):
    utiles = {}
    for clave, valor in dict(pedido or {}).items():
        if valor is None:
            continue
        if clave in {"etapas", "completo", "approval_token"}:
            continue
        utiles[clave] = valor
    return utiles


def _resumen_texto(sesion, resultado):
    captura = "Hay captura para revisar." if isinstance(resultado, dict) and (
        resultado.get("captura_despues") or resultado.get("capturas")
    ) else "Sin captura."
    siguiente = sesion.siguiente()
    if siguiente:
        cola = "La siguiente etapa es /%s y no corre hasta que apruebes en el chat." % siguiente
    else:
        cola = "Era la última etapa. Si apruebas, la sesión se cierra."
    return "Terminó /%s. %s %s El approval_token vale una sola vez." % (sesion.etapa_actual(), captura, cola)
