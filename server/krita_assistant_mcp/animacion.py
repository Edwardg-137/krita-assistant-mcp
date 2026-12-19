"""Comandos cuadro a cuadro: poses clave, transición, timing y limpieza.

Todos operan sobre una capa raster animada. El fps, la duración y el ritmo
salen del prompt o del `.design.md`. Si nadie los fijó, no se inventan.
"""

import re
from pathlib import Path

from krita_assistant_mcp.diseno import precedencia
from krita_assistant_mcp.etapas import ANTERIORES, ErrorEtapa, resolver
from krita_assistant_mcp.respaldos import respaldar_si_aplica


def ejecutar_animacion(etapa, **pedido) -> dict:
    from krita_assistant_mcp import ciclo

    _rechazar_vector(pedido.get("tipo_capa"))
    cliente = pedido["cliente"]
    info = ciclo._propiedades(cliente, etapa)
    from krita_assistant_mcp.rutas import workspace_del_documento

    workspace = workspace_del_documento(pedido["workspace"], pedido.get("ruta"), info)
    if pedido.get("borrar_claves") and not (info or {}).get("archivo"):
        raise ErrorEtapa("No borro fotogramas clave sin un respaldo del .kra.")
    path = ciclo._ruta_design(pedido.get("ruta"), info, workspace)
    vista = ciclo._leer_vista(path, workspace)
    plan = resolver(
        etapa.nombre,
        tipo=pedido.get("tipo"),
        capa=pedido.get("tipo_capa"),
        trazo=pedido.get("trazo"),
        rol=pedido.get("rol"),
        preset=pedido.get("preset"),
        presion=pedido.get("presion"),
        estilo=pedido.get("estilo"),
        nombre_capa=pedido.get("nombre_capa"),
        trabajo=vista,
        workspace=workspace,
        sin_puntos_de_linea=not _hay_puntos(pedido),
    )
    if plan["capa"] != "paintlayer":
        raise ErrorEtapa("En Krita la línea de tiempo solo admite fotogramas clave en capas raster (paintlayer).")
    fps, origen_fps = resolver_fps(pedido.get("fps"), vista)
    nombre = _nombre_destino(etapa, plan, info)
    ciclo._vigilar_destino(info, nombre, etapa.nombre)
    if nombre in ANTERIORES.get(etapa.nombre, ()):
        raise ErrorEtapa("/%s no pinta sobre la capa «%s»." % (etapa.nombre, nombre))
    fotogramas = _preparar_fotogramas(etapa, pedido)
    smears = _preparar_smears(pedido.get("smears"), plan)
    _rechazar_claves(etapa, pedido, fotogramas, smears)
    pinta = bool(
        fotogramas and any(item.get("puntos") or item.get("trazos") for item in fotogramas)
    ) or bool(smears)
    if pinta and plan["trazo"] in {"paintPath", "paintLine"}:
        ciclo._resolver_pincel(cliente, etapa, plan)
    elif pinta and plan["trazo"] == "ninguno":
        plan["trazo"] = "paintPath"
        ciclo._resolver_pincel(cliente, etapa, plan)
    respaldo = respaldar_si_aplica(info, workspace, pedido.get("momento"))
    if pedido.get("borrar_claves") and respaldo is None:
        raise ErrorEtapa("No borro fotogramas clave sin un respaldo del .kra.")
    antes = ciclo._capturar(cliente, etapa)
    operaciones = []
    detalle = _aplicar(
        etapa,
        pedido,
        cliente,
        info,
        plan,
        nombre,
        fps,
        fotogramas,
        smears,
        operaciones,
    )
    despues = ciclo._capturar(cliente, etapa)
    guardado = ciclo._guardar_documento(cliente, info)
    aviso = None if path is not None and Path(path).is_file() else "No existe <trabajo>.design.md. El registro no se escribió."
    ciclo._cerrar(
        path,
        workspace,
        "/" + etapa.nombre,
        [nombre],
        respaldo,
        _nota_animacion(plan, fps, origen_fps, pedido, detalle),
        pedido.get("momento"),
        plan,
        ciclo._meta_capas([nombre], plan, etapa.nombre),
    )
    return {
        "comando": etapa.nombre,
        "plan": plan,
        "fps": fps,
        "origen_fps": origen_fps,
        "respaldo": None if respaldo is None else str(respaldo),
        "captura_antes": antes,
        "captura_despues": despues,
        "operaciones": operaciones,
        "resultado": detalle,
        "design": None if path is None else str(path),
        "aviso_diseno": aviso,
        "modifico_documento": True,
        "guardado": None if not guardado else (guardado.get("ruta") or guardado.get("archivo")),
        "capa": nombre,
    }


def _hay_puntos(pedido):
    if isinstance(pedido.get("puntos"), list) and len(pedido["puntos"]) >= 2:
        return True
    for item in list(pedido.get("fotogramas") or []) + list(pedido.get("smears") or []):
        if isinstance(item, dict) and isinstance(item.get("puntos"), list) and len(item["puntos"]) >= 2:
            return True
        if isinstance(item, dict) and isinstance(item.get("trazos"), list) and item["trazos"]:
            return True
    return False


def resolver_fps(pedido, vista):
    """Prompt, luego el trabajo, luego el master. Sin defecto numérico."""
    campos = (vista or {}).get("campos") or {}
    maestro = ((vista or {}).get("maestro") or {}).get("campos") or {}
    return precedencia(
        _parse_fps(pedido),
        _parse_fps(campos.get("fps y duración")),
        _parse_fps(maestro.get("fps y duración")),
        None,
    )


def _parse_fps(valor):
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        numero = int(valor)
        return numero if 1 <= numero <= 240 else None
    texto = str(valor).strip()
    if not texto:
        return None
    encontrado = re.search(r"(\d+)", texto)
    if not encontrado:
        return None
    numero = int(encontrado.group(1))
    return numero if 1 <= numero <= 240 else None


def calcular_espaciado(claves, exposicion=None, aceleracion=False, frenado=False, pausas=None):
    """Cuántas veces hay que duplicar cada clave para el ritmo pedido. No borra nada."""
    numeros = sorted({int(clave) for clave in claves or []})
    extras = {clave: 0 for clave in numeros}
    if exposicion and exposicion > 1:
        for clave in numeros:
            extras[clave] += int(exposicion) - 1
    for pausa in pausas or []:
        if not isinstance(pausa, dict):
            continue
        fotograma = pausa.get("fotograma", pausa.get("en"))
        if fotograma is None or int(fotograma) not in extras:
            continue
        extras[int(fotograma)] += int(pausa.get("duracion") or pausa.get("fotogramas") or 0)
    if numeros and aceleracion:
        extras[numeros[0]] += len(numeros)
    if numeros and frenado:
        extras[numeros[-1]] += len(numeros)
    copias = []
    for clave in numeros:
        copias.extend([clave] * extras[clave])
    fin = None if not numeros else numeros[-1] + extras[numeros[-1]]
    inicio = numeros[0] if numeros else None
    return {"copias": copias, "inicio": inicio, "fin": fin, "exposicion": exposicion, "claves": numeros}


def exposicion_de(ritmo):
    if ritmo is None:
        return None
    texto = str(ritmo).strip().lower().replace("á", "a").replace("é", "e")
    compacto = texto.replace(" ", "")
    if compacto in {"1", "1s", "en1s", "enunos", "ones", "aunos"}:
        return 1
    if compacto in {"2", "2s", "en2s", "endoses", "twos", "adoses"}:
        return 2
    if "2" in compacto and "1" not in compacto:
        return 2
    if "1" in compacto:
        return 1
    return None


def _rechazar_vector(tipo_capa):
    if tipo_capa is None:
        return
    texto = str(tipo_capa).strip().lower()
    if "vector" in texto or texto == "svg":
        raise ErrorEtapa("En Krita la línea de tiempo solo admite fotogramas clave en capas raster (paintlayer).")


def _nombre_destino(etapa, plan, info):
    from krita_assistant_mcp import ciclo

    nombre = plan.get("nombre_capa") or etapa.nombre_capa
    if etapa.nombre == "limpieza" and nombre in ANTERIORES.get("limpieza", ()):
        raise ErrorEtapa("Limpieza no pinta ni borra la capa «%s»." % nombre)
    if etapa.nombre != "limpieza" or ciclo._ancla(info, nombre) is None:
        return nombre
    base = nombre
    indice = 2
    while ciclo._ancla(info, "%s %d" % (base, indice)) is not None:
        indice += 1
    return "%s %d" % (base, indice)


def _preparar_fotogramas(etapa, pedido):
    crudo = pedido.get("fotogramas")
    if etapa.nombre == "timing":
        return []
    if etapa.nombre == "transicion" and _modo(pedido) == "preparar":
        return _lista_fotogramas(crudo, exigir_puntos=False)
    if not crudo:
        raise ErrorEtapa("/%s necesita `fotogramas` con el número de cada fotograma." % etapa.nombre)
    exigir = etapa.nombre != "transicion" or _modo(pedido) == "dibujar"
    frames = _lista_fotogramas(crudo, exigir_puntos=exigir)
    if etapa.nombre == "poses-clave" and not frames:
        raise ErrorEtapa("Poses clave necesita al menos un extremo o breakdown.")
    return frames


def _lista_fotogramas(crudo, exigir_puntos):
    if crudo is None:
        return []
    if not isinstance(crudo, list) or not crudo:
        raise ErrorEtapa("`fotogramas` tiene que ser una lista.")
    salida = []
    for item in crudo:
        if isinstance(item, int) and not isinstance(item, bool):
            item = {"fotograma": item}
        if not isinstance(item, dict) or item.get("fotograma") is None:
            raise ErrorEtapa("Cada fotograma necesita su número.")
        puntos = item.get("puntos")
        trazos = item.get("trazos")
        tiene_puntos = isinstance(puntos, list) and len(puntos) >= 2
        tiene_lote = isinstance(trazos, list) and len(trazos) > 0
        if exigir_puntos and not tiene_puntos and not tiene_lote:
            raise ErrorEtapa("El fotograma %s necesita al menos dos puntos." % item.get("fotograma"))
        salida.append(
            {
                "fotograma": int(item["fotograma"]),
                "puntos": puntos,
                "trazos": trazos,
                "curva": item.get("curva"),
                "color": item.get("color"),
                "presion": item.get("presion"),
            }
        )
    return salida


def _preparar_smears(smears, plan):
    if not smears:
        return []
    if not isinstance(smears, list):
        raise ErrorEtapa("`smears` tiene que ser una lista de fotogramas con puntos.")
    salida = []
    for item in smears:
        if not isinstance(item, dict):
            raise ErrorEtapa("Cada smear necesita fotograma y puntos.")
        puntos = item.get("puntos")
        if not isinstance(puntos, list) or len(puntos) < 2:
            raise ErrorEtapa("El smear del fotograma %s necesita al menos dos puntos." % item.get("fotograma"))
        salida.append({"fotograma": int(item["fotograma"]), "puntos": puntos, "trazo": plan["trazo"]})
    return salida


def _modo(pedido):
    modo = str(pedido.get("modo") or "").strip().lower().replace("á", "a")
    if modo in {"preparar", "guias", "espacio"}:
        return "preparar"
    indicacion = str(pedido.get("indicacion") or "").lower()
    if modo in {"", "dibujar", "intermedios"} and any(palabra in indicacion for palabra in ("prepara", "esqueleto", "espacio en la")):
        if modo != "dibujar":
            return "preparar"
    if modo in {"", "dibujar", "intermedios"}:
        return "dibujar"
    raise ErrorEtapa("El modo de transición es dibujar o preparar.")


def _claves_protegidas(pedido):
    claves = pedido.get("claves") or []
    if isinstance(claves, int) and not isinstance(claves, bool):
        return {int(claves)}
    return {int(item) for item in claves}


def _rechazar_claves(etapa, pedido, fotogramas, smears):
    if pedido.get("alterar_claves"):
        return
    protegidas = _claves_protegidas(pedido)
    if etapa.nombre == "timing":
        numeros = set(protegidas)
        for item in pedido.get("fotogramas") or []:
            if isinstance(item, dict) and item.get("fotograma") is not None:
                numeros.add(int(item["fotograma"]))
            elif isinstance(item, int) and not isinstance(item, bool):
                numeros.add(int(item))
        for smear in smears:
            if smear["fotograma"] in numeros:
                raise ErrorEtapa("Timing no redibuja la pose del fotograma %d." % smear["fotograma"])
        return
    if etapa.nombre != "transicion":
        return
    for frame in fotogramas:
        if frame["fotograma"] in protegidas:
            raise ErrorEtapa(
                "Transición no altera la pose clave del fotograma %d. Pídelo con alterar_claves si hay que cambiarla."
                % frame["fotograma"]
            )


def _aplicar(etapa, pedido, cliente, info, plan, nombre, fps, fotogramas, smears, operaciones):
    from krita_assistant_mcp import ciclo

    if fps:
        ciclo._paso(cliente, etapa, "animacion.fps", {"fps": int(fps)})
        operaciones.append("animacion.fps")
    rango = _rango(pedido, fps)
    if etapa.nombre == "timing":
        ritmo = calcular_espaciado(
            _claves_de_timing(pedido),
            exposicion_de(pedido.get("ritmo")),
            bool(pedido.get("aceleracion")),
            bool(pedido.get("frenado")),
            pedido.get("pausas"),
        )
        if rango is None and ritmo["inicio"] is not None and (pedido.get("ritmo") or pedido.get("pausas") or pedido.get("aceleracion") or pedido.get("frenado")):
            rango = {"inicio": pedido.get("inicio") if pedido.get("inicio") is not None else ritmo["inicio"], "fin": ritmo["fin"]}
        if rango:
            ciclo._paso(cliente, etapa, "animacion.rango", rango)
            operaciones.append("animacion.rango")
        if ritmo["copias"] or smears or pedido.get("borrar_claves"):
            _asegurar_capa(ciclo, cliente, etapa, info, nombre, operaciones)
        for fotograma in ritmo["copias"]:
            _copiar(ciclo, cliente, etapa, nombre, fotograma, operaciones)
        for smear in smears:
            _pintar_en(ciclo, cliente, etapa, plan, nombre, smear["fotograma"], smear["puntos"], pedido, info, operaciones, insertar=True)
        for fotograma in pedido.get("borrar_claves") or []:
            ciclo._paso(cliente, etapa, "animacion.fotograma", {"fotograma": int(fotograma)})
            ciclo._paso(
                cliente,
                etapa,
                "animacion.clave",
                {"accion": "borrar", "fotograma": int(fotograma), "capa": nombre},
            )
            operaciones.append("animacion.clave")
        ritmo["smears"] = [item["fotograma"] for item in smears]
        return ritmo
    if rango:
        ciclo._paso(cliente, etapa, "animacion.rango", rango)
        operaciones.append("animacion.rango")
    _asegurar_capa(ciclo, cliente, etapa, info, nombre, operaciones)
    pintados = []
    for frame in fotogramas:
        if frame.get("trazos"):
            _pintar_lote_en(ciclo, cliente, etapa, plan, nombre, frame, pedido, operaciones)
        elif frame.get("puntos"):
            _pintar_en(ciclo, cliente, etapa, plan, nombre, frame["fotograma"], frame["puntos"], pedido, info, operaciones, insertar=True)
        else:
            ciclo._paso(
                cliente,
                etapa,
                "animacion.clave",
                {"accion": "insertar", "fotograma": frame["fotograma"], "capa": nombre},
            )
            ciclo._paso(cliente, etapa, "animacion.fotograma", {"fotograma": frame["fotograma"]})
            operaciones.append("animacion.clave")
        pintados.append(frame["fotograma"])
    if etapa.nombre in {"poses-clave", "transicion"}:
        ciclo._paso(cliente, etapa, "animacion.cebolla", {"activo": True})
        operaciones.append("animacion.cebolla")
    return {"fotogramas": pintados, "modo": _modo(pedido) if etapa.nombre == "transicion" else None, "cebolla": True}


def _claves_de_timing(pedido):
    crudo = pedido.get("fotogramas") or pedido.get("claves") or []
    numeros = []
    for item in crudo:
        if isinstance(item, dict):
            if item.get("fotograma") is not None:
                numeros.append(int(item["fotograma"]))
        elif isinstance(item, int) and not isinstance(item, bool):
            numeros.append(int(item))
    return numeros


def _rango(pedido, fps):
    inicio = pedido.get("inicio")
    fin = pedido.get("fin")
    if inicio is None and fin is None and not pedido.get("duracion"):
        return None
    inicio = 0 if inicio is None else int(inicio)
    if fin is None and pedido.get("duracion") is not None:
        duracion = pedido.get("duracion")
        if isinstance(duracion, str) and re.search(r"s|seg", duracion.lower()):
            if not fps:
                raise ErrorEtapa("Para una duración en segundos hace falta el fps del prompt o del .design.md.")
            segundos = float(re.search(r"(\d+(?:[.,]\d+)?)", duracion).group(1).replace(",", "."))
            cuadros = max(1, int(round(segundos * int(fps))))
        else:
            cuadros = int(duracion)
        fin = inicio + cuadros - 1
    if fin is None:
        raise ErrorEtapa("El rango necesita fin o duración.")
    return {"inicio": inicio, "fin": int(fin)}


def _asegurar_capa(ciclo, cliente, etapa, info, nombre, operaciones):
    if ciclo._ancla(info, nombre) is None:
        ciclo._paso(cliente, etapa, "capa.crear_raster", {"nombre": nombre})
        operaciones.append("capa.crear_raster")


def _copiar(ciclo, cliente, etapa, nombre, fotograma, operaciones):
    ciclo._paso(cliente, etapa, "animacion.fotograma", {"fotograma": int(fotograma)})
    ciclo._paso(
        cliente,
        etapa,
        "animacion.clave",
        {"accion": "copiar", "fotograma": int(fotograma), "capa": nombre},
    )
    operaciones.append("animacion.clave")


def _pintar_lote_en(ciclo, cliente, etapa, plan, nombre, frame, pedido, operaciones):
    ciclo._paso(
        cliente,
        etapa,
        "animacion.clave",
        {"accion": "insertar", "fotograma": int(frame["fotograma"]), "capa": nombre},
    )
    operaciones.append("animacion.clave")
    ciclo._paso(cliente, etapa, "animacion.fotograma", {"fotograma": int(frame["fotograma"])})
    operaciones.append("animacion.fotograma")
    local = dict(pedido)
    local["trazos"] = frame["trazos"]
    if frame.get("curva") is not None:
        local["curva"] = frame["curva"]
    if frame.get("color") is not None:
        local["color"] = frame["color"]
    if frame.get("presion") is not None:
        local["presion"] = frame["presion"]
    ciclo._pintar_lote(cliente, etapa, plan, local, nombre, plan.get("preset_usado"))
    operaciones.append("trazo.lote")


def _pintar_en(ciclo, cliente, etapa, plan, nombre, fotograma, puntos, pedido, info, operaciones, insertar):
    if insertar:
        ciclo._paso(
            cliente,
            etapa,
            "animacion.clave",
            {"accion": "insertar", "fotograma": int(fotograma), "capa": nombre},
        )
        operaciones.append("animacion.clave")
    ciclo._paso(cliente, etapa, "animacion.fotograma", {"fotograma": int(fotograma)})
    operaciones.append("animacion.fotograma")
    trazo = "paintPath" if plan["trazo"] == "ninguno" else plan["trazo"]
    plan_local = dict(plan)
    plan_local["trazo"] = trazo
    ciclo._pintar(
        cliente,
        etapa,
        plan_local,
        nombre,
        puntos,
        None,
        pedido.get("color"),
        pedido.get("tamano"),
        pedido.get("opacidad"),
        plan.get("preset_usado"),
        info,
    )
    operaciones.append("trazo.pintar" if trazo == "paintPath" else "trazo.linea")


def _nota_animacion(plan, fps, origen_fps, pedido, detalle):
    partes = []
    if fps:
        partes.append("fps %s (%s)" % (fps, origen_fps))
    if pedido.get("ritmo"):
        partes.append("ritmo %s" % pedido.get("ritmo"))
    if isinstance(detalle, dict) and detalle.get("fotogramas") is not None:
        partes.append("fotogramas %s" % ", ".join(str(numero) for numero in detalle["fotogramas"]))
    if isinstance(detalle, dict) and detalle.get("modo"):
        partes.append("modo %s" % detalle["modo"])
    if isinstance(detalle, dict) and detalle.get("smears"):
        partes.append("smears %s" % ", ".join(str(numero) for numero in detalle["smears"]))
    extra = "; ".join(partes)
    indicacion = " ".join(str(pedido.get("indicacion") or "").split())
    return " ".join(parte for parte in (extra, indicacion) if parte)
