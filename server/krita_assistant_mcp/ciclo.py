"""Ciclo de un comando de dibujo: diseño, respaldo, capturas, trazo y registro.

`/revisar` no entra en ese ciclo: solo lee el diseño y captura. `/idea` escribe
el `.design.md` y no pinta; el lienzo se toca únicamente si el prompt lo pide.
"""

from pathlib import Path

from krita_assistant_mcp.anatomia import (
    ErrorAnatomia,
    parece_humano,
    svg_huesos,
    svg_volumenes,
    validar_huesos,
    validar_volumenes,
)
from krita_assistant_mcp.curvas import es_taper, preparar_puntos
from krita_assistant_mcp.diseno import (
    ErrorDiseno,
    actualizar_capas,
    crear_o_actualizar,
    es_master,
    exigir_design,
    guardar_ajustes_etapa,
    leer,
    registrar_accion,
)
from krita_assistant_mcp.etapas import (
    ANTERIORES,
    TRAZOS_RASTER,
    ErrorEtapa,
    nombre_etapa,
    obtener,
    permitido,
    resolver,
)
from krita_assistant_mcp.puente import ErrorKrita
from krita_assistant_mcp.respaldos import respaldar_si_aplica
from krita_assistant_mcp.rutas import workspace_actual, workspace_del_documento
from krita_assistant_plugin.pinceles import resolver_rol
from krita_assistant_plugin.referencias import es_referencia

_TAMANO_CAPTURA = 1280


def ejecutar_etapa(
    comando,
    *,
    ruta=None,
    indicacion=None,
    tipo=None,
    tipo_capa=None,
    trazo=None,
    rol=None,
    preset=None,
    presion=None,
    nombre_capa=None,
    puntos=None,
    svg=None,
    color=None,
    tamano=None,
    opacidad=None,
    zonas=None,
    estilo=None,
    master=None,
    crear_master=False,
    preparar_lienzo=False,
    grupos=None,
    ancho=None,
    alto=None,
    titulo=None,
    lienzo=None,
    sujeto=None,
    proporciones=None,
    referencias=None,
    pendientes=None,
    decision=None,
    paleta=None,
    fps=None,
    capas_captura=None,
    modo_fusion=None,
    heredar_alfa=None,
    trazos=None,
    curva=None,
    anatomia=None,
    fotogramas=None,
    inicio=None,
    fin=None,
    ritmo=None,
    duracion=None,
    modo=None,
    alterar_claves=False,
    claves=None,
    smears=None,
    borrar_claves=None,
    pausas=None,
    aceleracion=False,
    frenado=False,
    columnas=None,
    filas=None,
    formatos=None,
    nombre_salida=None,
    carpeta=None,
    cliente=None,
    workspace=None,
    momento=None,
    _desde_animar=False,
) -> dict:
    """Corre un comando de la etapa 3. El cliente de Krita se puede inyectar en pruebas."""
    nombre = nombre_etapa(comando)
    etapa = obtener(nombre)
    cliente = cliente or _cliente_defecto()
    workspace = workspace or workspace_actual()
    if not _desde_animar:
        from krita_assistant_mcp.animar import exigir_puede_ejecutar

        exigir_puede_ejecutar(comando=nombre)
    if etapa.nombre == "animar":
        raise ErrorEtapa("Usa animar_iniciar. etapa_ejecutar no recorre /animar: la pausa la impone el servidor.")
    if etapa.nombre == "exportar":
        from krita_assistant_mcp.exportar import exportar_documento

        return exportar_documento(
            ruta=ruta,
            tipo=tipo,
            formatos=formatos,
            fps=fps,
            columnas=columnas,
            filas=filas,
            nombre=nombre_salida,
            carpeta=carpeta,
            inicio=inicio,
            fin=fin,
            indicacion=indicacion,
            cliente=cliente,
            workspace=workspace,
            momento=momento,
            _desde_animar=_desde_animar,
        )
    if etapa.nombre in {"poses-clave", "transicion", "timing", "limpieza"}:
        from krita_assistant_mcp.animacion import ejecutar_animacion

        return ejecutar_animacion(
            etapa,
            ruta=ruta,
            indicacion=indicacion,
            tipo=tipo,
            tipo_capa=tipo_capa,
            trazo=trazo,
            rol=rol,
            preset=preset,
            presion=presion,
            nombre_capa=nombre_capa,
            puntos=puntos,
            color=color,
            tamano=tamano,
            opacidad=opacidad,
            estilo=estilo,
            fps=fps,
            fotogramas=fotogramas,
            inicio=inicio,
            fin=fin,
            ritmo=ritmo,
            duracion=duracion,
            modo=modo,
            alterar_claves=alterar_claves,
            claves=claves,
            smears=smears,
            trazos=trazos,
            curva=curva,
            borrar_claves=borrar_claves,
            pausas=pausas,
            aceleracion=aceleracion,
            frenado=frenado,
            cliente=cliente,
            workspace=workspace,
            momento=momento,
        )
    if etapa.nombre == "revisar":
        return _revisar(
            etapa,
            ruta=ruta,
            indicacion=indicacion,
            capas_captura=capas_captura,
            puntos=puntos,
            svg=svg,
            color=color,
            zonas=zonas,
            tipo_capa=tipo_capa,
            trazo=trazo,
            rol=rol,
            preset=preset,
            presion=presion,
            nombre_capa=nombre_capa,
            grupos=grupos,
            preparar_lienzo=preparar_lienzo,
            ancho=ancho,
            alto=alto,
            cliente=cliente,
            workspace=workspace,
        )
    if etapa.nombre == "idea":
        return _idea(
            etapa,
            ruta=ruta,
            indicacion=indicacion,
            tipo=tipo,
            master=master,
            crear_master=crear_master,
            preparar_lienzo=preparar_lienzo,
            grupos=grupos,
            ancho=ancho,
            alto=alto,
            titulo=titulo,
            lienzo=lienzo,
            sujeto=sujeto,
            estilo=estilo,
            proporciones=proporciones,
            referencias=referencias,
            pendientes=pendientes,
            decision=decision,
            paleta=paleta,
            fps=fps,
            puntos=puntos,
            svg=svg,
            color=color,
            zonas=zonas,
            cliente=cliente,
            workspace=workspace,
            momento=momento,
        )
    return _dibujar(
        etapa,
        ruta=ruta,
        indicacion=indicacion,
        tipo=tipo,
        tipo_capa=tipo_capa,
        trazo=trazo,
        rol=rol,
        preset=preset,
        presion=presion,
        nombre_capa=nombre_capa,
        puntos=puntos,
        svg=svg,
        color=color,
        tamano=tamano,
        opacidad=opacidad,
        zonas=zonas,
        estilo=estilo,
        modo_fusion=modo_fusion,
            heredar_alfa=heredar_alfa,
            trazos=trazos,
            curva=curva,
            anatomia=anatomia,
            sujeto=sujeto,
            cliente=cliente,
        workspace=workspace,
        momento=momento,
    )


def _cliente_defecto():
    from krita_assistant_mcp.flujo import cliente_por_defecto

    return cliente_por_defecto()


def _paso(cliente, etapa, metodo, params):
    if not permitido(etapa.nombre, metodo):
        raise ErrorEtapa("/%s no puede llamar a %s." % (etapa.nombre, metodo))
    limpio = {clave: valor for clave, valor in dict(params or {}).items() if valor is not None}
    return cliente.llamar(metodo, limpio)


def _propiedades(cliente, etapa):
    try:
        datos = _paso(cliente, etapa, "documento.propiedades", {})
    except ErrorKrita as exc:
        mensaje = str(exc).lower()
        if "documento" in mensaje:
            return None
        raise
    return datos or None


def _ruta_design(ruta, info, workspace):
    if ruta:
        return exigir_design(ruta, workspace)
    archivo = (info or {}).get("archivo")
    if not archivo:
        return None
    candidato = Path(archivo).with_name(Path(archivo).stem + ".design.md")
    try:
        return exigir_design(candidato, workspace)
    except ErrorDiseno:
        return None


def _leer_vista(path, workspace):
    if path is None or not Path(path).is_file():
        return None
    return leer(path, workspace)


def _buscar(capas, nombre):
    for capa in capas or []:
        if capa.get("nombre") == nombre:
            return capa
        hallado = _buscar(capa.get("hijos"), nombre)
        if hallado:
            return hallado
    return None


def _rechazar_referencia(nombre):
    if nombre and "referencia:" in str(nombre).lower():
        raise ErrorEtapa(
            "La capa «%s» es de referencia: se queda bloqueada, oculta y fuera de esta etapa." % nombre
        )


def _vigilar_destino(info, nombre, comando):
    _rechazar_referencia(nombre)
    if nombre in ANTERIORES.get(nombre_etapa(comando), ()):
        raise ErrorEtapa("/%s no pinta sobre la capa «%s»." % (nombre_etapa(comando), nombre))
    encontrada = _buscar((info or {}).get("capas"), nombre)
    if not encontrada:
        return None
    if es_referencia(encontrada):
        raise ErrorEtapa("La capa «%s» es de referencia y no se modifica." % nombre)
    if encontrada.get("locked") or encontrada.get("bloqueada"):
        raise ErrorEtapa("La capa «%s» está bloqueada. No la modifico." % nombre)
    return encontrada


def _tipo_real_compatible(encontrada, capa):
    if not encontrada or not encontrada.get("tipo"):
        return
    esperado = {"vector": "vectorlayer", "paintlayer": "paintlayer"}.get(capa)
    if esperado and encontrada.get("tipo") != esperado:
        raise ErrorEtapa(
            "La capa «%s» es %s y esta etapa pide %s. No la borro ni la convierto."
            % (encontrada.get("nombre"), encontrada.get("tipo"), esperado)
        )


def _svg_sin_imagen(svg):
    if svg is None:
        return
    texto = str(svg)
    if "<image" in texto.lower() or "data:image" in texto.lower():
        raise ErrorEtapa("El SVG no puede incluir imágenes. Las guías son trazos editables.")


def _exigir_geometria(plan, puntos, svg, color, zonas, trazos=None):
    if trazos:
        if not isinstance(trazos, list) or not trazos:
            raise ErrorEtapa("«trazos» tiene que ser una lista con al menos un trazo.")
        return
    trazo = plan["trazo"]
    if trazo in {"paintPath", "paintLine", "poligono"}:
        if not isinstance(puntos, list) or len(puntos) < 2:
            raise ErrorEtapa("Hacen falta al menos dos puntos [x, y] o [x, y, presión].")
        if trazo == "poligono" and len(puntos) < 3:
            raise ErrorEtapa("Un polígono cerrado necesita al menos tres puntos.")
    elif trazo == "svg":
        if not isinstance(svg, str) or not svg.strip():
            raise ErrorEtapa("Esta etapa pide formas SVG editables en el argumento svg.")
        _svg_sin_imagen(svg)
    elif trazo == "relleno":
        if not color and not zonas:
            raise ErrorEtapa("El color necesita un color (#RRGGBB) o una lista de zonas.")


def _capturar(cliente, etapa):
    return _paso(cliente, etapa, "captura.lienzo", {"tamano_maximo": _TAMANO_CAPTURA})


def _ancla(info, nombre):
    return _buscar((info or {}).get("capas"), nombre)


def _nota(plan, extra=""):
    partes = ["capa %s" % plan["capa"], "trazo %s" % plan["trazo"]]
    if plan.get("rol"):
        partes.append("rol %s" % plan["rol"])
    if plan.get("preset_usado"):
        partes.append("pincel %s" % plan["preset_usado"])
    elif plan.get("preset"):
        partes.append("pincel %s" % plan["preset"])
    texto = ", ".join(partes) + "."
    if extra:
        texto += " " + extra.strip()
    return texto


def _ajustes_prompt(plan):
    ajustes = {}
    if plan["origen_capa"] == "prompt":
        ajustes["capa"] = plan["capa"]
    if plan["origen_trazo"] == "prompt":
        ajustes["trazo"] = plan["trazo"]
    if plan["origen_rol"] == "prompt" and plan.get("rol"):
        ajustes["rol"] = plan["rol"]
    if plan["origen_presion"] == "prompt":
        ajustes["presion"] = "si" if plan["presion"] else "no"
    pinceles = {}
    if plan["origen_preset"] == "prompt" and plan.get("preset") and plan.get("rol"):
        pinceles[plan["rol"]] = {"preset": plan["preset"]}
    return ajustes, pinceles


def _cerrar(path, workspace, comando, capas, respaldo, nota, momento, plan, capas_meta=None):
    if path is None or not Path(path).is_file():
        return None
    if es_master(Path(path)):
        return None
    ajustes, pinceles = _ajustes_prompt(plan) if plan else ({}, {})
    if ajustes or pinceles:
        guardar_ajustes_etapa(path, nombre_etapa(comando), ajustes, pinceles, workspace)
    if capas_meta:
        actualizar_capas(path, capas_meta, workspace)
    return registrar_accion(path, comando, capas, str(respaldo) if respaldo else None, nota, momento, workspace)


def _meta_capas(nombres, plan, comando):
    tipo = (plan or {}).get("capa") or ""
    return [
        {
            "capa": nombre,
            "tipo": tipo,
            "etapa": nombre_etapa(comando),
            "creada_por": "etapa_ejecutar",
            "bloqueada": "no",
        }
        for nombre in nombres
        if nombre
    ]


def _guardar_documento(cliente, info):
    """Persiste el .kra. No pasa por el flujo que copia otro respaldo."""
    if not (info or {}).get("archivo"):
        return None
    return cliente.llamar("documento.guardar", {})


def _sin_puntos_de_linea(pedido):
    puntos = pedido.get("puntos")
    if isinstance(puntos, list) and len(puntos) >= 2:
        return False
    for item in pedido.get("trazos") or []:
        if not isinstance(item, dict):
            continue
        tipo = str(item.get("trazo") or item.get("tipo") or "").strip().lower()
        if tipo in {"relleno", "poligono", "relleno_forma", "fill"}:
            continue
        puntos_item = item.get("puntos")
        if isinstance(puntos_item, list) and len(puntos_item) >= 2:
            return False
    return True


def _resolver_pincel(cliente, etapa, plan):
    if not plan.get("rol") or plan["trazo"] not in TRAZOS_RASTER:
        plan["preset_usado"] = None
        return None
    listado = _paso(cliente, etapa, "pincel.listar", {}) or {}
    usado = resolver_rol(plan["rol"], listado.get("presets") or [], preset_pedido=plan.get("preset"))
    plan["preset_usado"] = usado
    return usado


def _asegurar_capa(cliente, etapa, plan, encontrada, nombre):
    if encontrada is not None or plan["capa"] in {None, "ninguna"}:
        return
    metodo = "capa.crear_vector" if plan["capa"] == "vector" else "capa.crear_raster"
    _paso(cliente, etapa, metodo, {"nombre": nombre})


def _pintar(cliente, etapa, plan, nombre, puntos, svg, color, tamano, opacidad, preset, info):
    if plan["trazo"] == "paintPath":
        return _paso(
            cliente,
            etapa,
            "trazo.pintar",
            {
                "puntos": puntos,
                "nombre_capa": nombre,
                "preset": preset,
                "color": color,
                "tamano": tamano,
                "opacidad": opacidad,
                "incluir_captura": False,
            },
        )
    if plan["trazo"] == "paintLine":
        return _paso(
            cliente,
            etapa,
            "trazo.linea",
            {
                "puntos": puntos,
                "capa": nombre,
                "preset": preset,
                "color": color,
                "tamano": tamano,
                "opacidad": opacidad,
            },
        )
    if plan["trazo"] == "poligono":
        return _paso(
            cliente,
            etapa,
            "forma.poligono",
            {
                "puntos": puntos,
                "capa": nombre,
                "nombre": nombre,
                "color": color,
                "opacidad": opacidad,
                "grosor": tamano,
            },
        )
    if plan["trazo"] == "svg":
        return _paso(cliente, etapa, "vector.anadir", {"svg": svg, "capa": nombre, "nombre": nombre})
    if plan["trazo"] == "relleno":
        return _paso(
            cliente,
            etapa,
            "forma.rellenar",
            {
                "capa": nombre,
                "nombre": nombre,
                "color": color,
                "x": 0,
                "y": 0,
                "ancho": (info or {}).get("ancho"),
                "alto": (info or {}).get("alto"),
            },
        )
    raise ErrorEtapa("/%s no tiene un trazo que pintar." % etapa.nombre)


def _zonas_de_color(zonas, color, nombre_base, info):
    if not zonas:
        if not (info or {}).get("ancho") or not (info or {}).get("alto"):
            raise ErrorEtapa("El relleno necesita el ancho y el alto del lienzo.")
        return [
            {
                "nombre": nombre_base or "Color",
                "color": color,
                "x": 0,
                "y": 0,
                "ancho": info.get("ancho"),
                "alto": info.get("alto"),
            }
        ]
    salida = []
    for indice, item in enumerate(zonas, start=1):
        if isinstance(item, str):
            texto = item.strip()
            if texto.startswith("#"):
                item = {"color": texto}
            elif ":" in texto:
                nombre, hexo = texto.split(":", 1)
                item = {"nombre": nombre.strip(), "color": hexo.strip()}
            else:
                item = {"nombre": texto, "color": color}
        if not isinstance(item, dict):
            raise ErrorEtapa("Cada zona de color tiene que ser un nombre, un hex o un objeto.")
        nombre = str(item.get("nombre") or "").strip()
        if not nombre:
            nombre = nombre_base if len(zonas) == 1 else "Color %d" % indice
        elif nombre.lower() != "color" and not nombre.lower().startswith("color"):
            nombre = "Color %s" % nombre
        _rechazar_referencia(nombre)
        color_zona = item.get("color") or color
        ancho = item.get("ancho") or (info or {}).get("ancho")
        alto = item.get("alto") or (info or {}).get("alto")
        if not color_zona:
            raise ErrorEtapa("La zona «%s» no trae color." % nombre)
        if not ancho or not alto:
            raise ErrorEtapa("La zona «%s» necesita ancho y alto." % nombre)
        salida.append(
            {
                "nombre": nombre,
                "color": color_zona,
                "x": item.get("x", 0),
                "y": item.get("y", 0),
                "ancho": ancho,
                "alto": alto,
                "orden": item.get("orden"),
            }
        )
    return salida


def _exigir_plan_permitido(etapa, plan):
    if plan["capa"] == "vector":
        metodo_capa = "capa.crear_vector"
    elif plan["capa"] == "paintlayer":
        metodo_capa = "capa.crear_raster"
    else:
        metodo_capa = None
    for candidato in (metodo_capa, _metodo_trazo(plan["trazo"])):
        if candidato and not permitido(etapa.nombre, candidato):
            raise ErrorEtapa("/%s no puede usar %s." % (etapa.nombre, candidato))


def _dibujar(etapa, **pedido):
    _svg_sin_imagen(pedido.get("svg"))
    _rechazar_referencia(pedido.get("nombre_capa"))
    cliente = pedido["cliente"]
    info = _propiedades(cliente, etapa)
    workspace = workspace_del_documento(pedido["workspace"], pedido.get("ruta"), info)
    path = _ruta_design(pedido.get("ruta"), info, workspace)
    vista = _leer_vista(path, workspace)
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
        sin_puntos_de_linea=_sin_puntos_de_linea(pedido),
    )
    svg = _svg_anatomico(etapa, pedido, info, plan)
    _exigir_geometria(
        plan,
        pedido.get("puntos"),
        svg,
        pedido.get("color"),
        pedido.get("zonas"),
        pedido.get("trazos"),
    )
    _exigir_plan_permitido(etapa, plan)
    if plan["trazo"] == "relleno" and (not (info or {}).get("ancho") or not (info or {}).get("alto")):
        if not pedido.get("zonas"):
            raise ErrorEtapa("El relleno necesita el ancho y el alto del lienzo.")
    nombres = _nombres_de_pintura(etapa, plan, pedido, info)
    for nombre in nombres:
        encontrada = _vigilar_destino(info, nombre, etapa.nombre)
        _tipo_real_compatible(encontrada, plan["capa"])
    preset = _resolver_pincel(cliente, etapa, plan)
    respaldo = respaldar_si_aplica(info, workspace, pedido.get("momento"))
    antes = _capturar(cliente, etapa)
    operaciones = []
    if etapa.nombre == "color":
        resultado = _pintar_color(cliente, etapa, plan, pedido, info, operaciones)
    elif etapa.nombre == "sombras":
        resultado = _pintar_sombras(cliente, etapa, plan, pedido, info, preset, operaciones)
    else:
        nombre = nombres[0]
        if pedido.get("trazos"):
            if not permitido(etapa.nombre, "trazo.lote"):
                raise ErrorEtapa("/%s no puede usar trazo.lote." % etapa.nombre)
            if _ancla(info, nombre) is None and plan["capa"] != "vector":
                _asegurar_capa(cliente, etapa, plan, None, nombre)
                operaciones.append("capa.crear_raster")
            resultado = _pintar_lote(cliente, etapa, plan, pedido, nombre, preset)
            operaciones.append("trazo.lote")
        else:
            if _ancla(info, nombre) is None:
                _asegurar_capa(cliente, etapa, plan, None, nombre)
                operaciones.append("capa.crear_vector" if plan["capa"] == "vector" else "capa.crear_raster")
            puntos = _puntos_listos(pedido.get("puntos"), pedido.get("curva"), pedido.get("presion"), plan["trazo"] == "poligono")
            resultado = _pintar(
                cliente,
                etapa,
                plan,
                nombre,
                puntos,
                svg,
                pedido.get("color"),
                pedido.get("tamano"),
                pedido.get("opacidad"),
                preset,
                info,
            )
            operaciones.append(_metodo_trazo(plan["trazo"]))
    despues = _capturar(cliente, etapa)
    guardado = _guardar_documento(cliente, info)
    aviso = None if path is not None and Path(path).is_file() else "No existe <trabajo>.design.md. El registro no se escribió."
    _cerrar(
        path,
        workspace,
        "/" + etapa.nombre,
        nombres,
        respaldo,
        _nota(plan, " ".join(str(pedido.get("indicacion") or "").split())),
        pedido.get("momento"),
        plan,
        _meta_capas(nombres, plan, etapa.nombre),
    )
    return {
        "comando": etapa.nombre,
        "plan": plan,
        "respaldo": None if respaldo is None else str(respaldo),
        "captura_antes": antes,
        "captura_despues": despues,
        "operaciones": operaciones,
        "resultado": resultado,
        "design": None if path is None else str(path),
        "aviso_diseno": aviso,
        "modifico_documento": True,
        "guardado": None if not guardado else guardado.get("ruta") or guardado.get("archivo"),
    }


def _va_encima(zona):
    orden = str(zona.get("orden") or "").lower()
    if orden in {"encima", "sobre", "arriba"}:
        return True
    nombre = str(zona.get("nombre") or "").lower()
    return any(clave in nombre for clave in ("luz", "luces", "rim", "brillo"))


def _puntos_listos(puntos, curva, presion, cerrado=False):
    if not isinstance(puntos, list) or len(puntos) < 2:
        return puntos
    if not curva and not es_taper(presion):
        return puntos
    try:
        return preparar_puntos(puntos, curva=curva, presion=presion, cerrado=cerrado)
    except ValueError as exc:
        raise ErrorEtapa(str(exc)) from exc


def _svg_anatomico(etapa, pedido, info, plan):
    svg = pedido.get("svg")
    if plan.get("trazo") != "svg" or etapa.nombre not in {"huesos", "volumenes"}:
        return svg
    anatomia = pedido.get("anatomia")
    humano = (
        anatomia in (True, "humano", "humana")
        or isinstance(anatomia, dict)
        or parece_humano(pedido.get("sujeto"), pedido.get("indicacion"), anatomia)
    )
    if not humano:
        return svg
    validar = validar_huesos if etapa.nombre == "huesos" else validar_volumenes
    if isinstance(svg, str) and svg.strip():
        try:
            validar(svg)
        except ErrorAnatomia as exc:
            raise ErrorEtapa(str(exc)) from exc
        return svg
    pose = anatomia if isinstance(anatomia, dict) else {}
    ancho = int((info or {}).get("ancho") or 1920)
    alto = int((info or {}).get("alto") or 1080)
    return svg_huesos(pose, ancho, alto) if etapa.nombre == "huesos" else svg_volumenes(pose, ancho, alto)


def _tipo_lote(crudo, plan):
    tipo = str(crudo.get("tipo") or crudo.get("trazo") or "").strip().lower().replace("_", "").replace(" ", "")
    if tipo in {"poligono", "rellenoforma", "silueta", "fill"}:
        return "poligono"
    if tipo in {"path", "paintpath"}:
        return "path"
    if tipo in {"linea", "paintline"}:
        return "linea"
    return "linea" if plan.get("trazo") == "paintLine" else "path"


def _pintar_lote(cliente, etapa, plan, pedido, nombre, preset):
    items = []
    for crudo in pedido["trazos"]:
        if not isinstance(crudo, dict):
            raise ErrorEtapa("Cada trazo del lote tiene que ser un objeto.")
        tipo = _tipo_lote(crudo, plan)
        puntos = _puntos_listos(
            crudo.get("puntos"),
            crudo.get("curva", pedido.get("curva")),
            crudo.get("presion", pedido.get("presion")),
            tipo == "poligono",
        )
        capa = crudo.get("capa") or crudo.get("nombre") or nombre
        items.append(
            {
                "tipo": tipo,
                "puntos": puntos,
                "capa": capa,
                "nombre": capa,
                "preset": crudo.get("preset") or preset,
                "color": crudo.get("color", pedido.get("color")),
                "tamano": crudo.get("grosor", crudo.get("tamano", crudo.get("size", pedido.get("tamano")))),
                "opacidad": crudo.get("opacidad", pedido.get("opacidad")),
                "modo_fusion": crudo.get("modo_fusion"),
                "heredar_alfa": crudo.get("heredar_alfa"),
            }
        )
    return _paso(cliente, etapa, "trazo.lote", {"trazos": items})


def _metodo_trazo(trazo):
    return {
        "paintPath": "trazo.pintar",
        "paintLine": "trazo.linea",
        "svg": "vector.anadir",
        "relleno": "forma.rellenar",
        "poligono": "forma.poligono",
    }.get(trazo, trazo)


def _nombres_de_pintura(etapa, plan, pedido, info):
    if etapa.nombre == "color":
        zonas = _zonas_de_color(pedido.get("zonas"), pedido.get("color"), plan.get("nombre_capa"), info)
        return [zona["nombre"] for zona in zonas]
    return [plan["nombre_capa"]]


def _pintar_color(cliente, etapa, plan, pedido, info, operaciones):
    zonas = _zonas_de_color(pedido.get("zonas"), pedido.get("color"), plan.get("nombre_capa"), info)
    lineart = "Lineart" if _ancla(info, "Lineart") else None
    resultados = []
    piso = None
    for zona in zonas:
        if _ancla(info, zona["nombre"]) is None:
            _asegurar_capa(cliente, etapa, plan, None, zona["nombre"])
            operaciones.append("capa.crear_vector" if plan["capa"] == "vector" else "capa.crear_raster")
        if lineart:
            # La base queda justo bajo Lineart. El color siguiente va debajo de esa pila.
            # Una luz o un rim queda bajo Lineart y encima de la base.
            ancla = lineart if piso is None or _va_encima(zona) else piso
            _paso(cliente, etapa, "capa.mover", {"capa": zona["nombre"], "debajo_de": ancla})
            operaciones.append("capa.mover")
            if not _va_encima(zona):
                piso = zona["nombre"]
        resultados.append(
            _paso(
                cliente,
                etapa,
                "forma.rellenar" if plan["trazo"] == "relleno" else _metodo_trazo(plan["trazo"]),
                _params_zona(plan, zona, pedido),
            )
        )
        operaciones.append(_metodo_trazo(plan["trazo"]))
    return resultados


def _params_zona(plan, zona, pedido):
    if plan["trazo"] == "relleno":
        return {
            "capa": zona["nombre"],
            "nombre": zona["nombre"],
            "color": zona["color"],
            "x": zona["x"],
            "y": zona["y"],
            "ancho": zona["ancho"],
            "alto": zona["alto"],
        }
    if plan["trazo"] == "paintPath":
        return {
            "puntos": pedido.get("puntos"),
            "nombre_capa": zona["nombre"],
            "preset": plan.get("preset_usado"),
            "color": zona["color"],
            "tamano": pedido.get("tamano"),
            "opacidad": pedido.get("opacidad"),
            "incluir_captura": False,
        }
    return {
        "puntos": pedido.get("puntos"),
        "capa": zona["nombre"],
        "preset": plan.get("preset_usado"),
        "color": zona["color"],
        "tamano": pedido.get("tamano"),
        "opacidad": pedido.get("opacidad"),
    }


def _pintar_sombras(cliente, etapa, plan, pedido, info, preset, operaciones):
    nombre = plan["nombre_capa"]
    if _ancla(info, nombre) is None:
        _asegurar_capa(cliente, etapa, plan, None, nombre)
        operaciones.append("capa.crear_vector" if plan["capa"] == "vector" else "capa.crear_raster")
    if _ancla(info, "Lineart"):
        _paso(cliente, etapa, "capa.mover", {"capa": nombre, "debajo_de": "Lineart"})
        operaciones.append("capa.mover")
    cel = "cel" in str(plan.get("estilo") or "").lower()
    modo = pedido.get("modo_fusion") or ("normal" if cel else "multiply")
    heredar = True if pedido.get("heredar_alfa") is None else bool(pedido.get("heredar_alfa"))
    _paso(cliente, etapa, "capa.modo_fusion", {"capa": nombre, "modo": modo, "heredar_alfa": heredar})
    operaciones.append("capa.modo_fusion")
    if pedido.get("trazos"):
        if not permitido(etapa.nombre, "trazo.lote"):
            raise ErrorEtapa("/%s no puede usar trazo.lote." % etapa.nombre)
        operaciones.append("trazo.lote")
        return _pintar_lote(cliente, etapa, plan, pedido, nombre, preset)
    resultado = _pintar(
        cliente,
        etapa,
        plan,
        nombre,
        pedido.get("puntos"),
        pedido.get("svg"),
        pedido.get("color"),
        pedido.get("tamano"),
        pedido.get("opacidad"),
        preset,
        info,
    )
    operaciones.append(_metodo_trazo(plan["trazo"]))
    return resultado


def _revisar(etapa, **pedido):
    for clave in (
        "puntos",
        "svg",
        "color",
        "zonas",
        "tipo_capa",
        "trazo",
        "rol",
        "preset",
        "presion",
        "nombre_capa",
        "grupos",
        "preparar_lienzo",
        "ancho",
        "alto",
    ):
        valor = pedido.get(clave)
        if valor not in (None, False, "", []):
            raise ErrorEtapa("Revisar es solo lectura y no acepta %s." % clave)
    _svg_sin_imagen(pedido.get("svg"))
    cliente = pedido["cliente"]
    info = _propiedades(cliente, etapa)
    workspace = workspace_del_documento(pedido["workspace"], pedido.get("ruta"), info)
    path = _ruta_design(pedido.get("ruta"), info, workspace)
    antes = None
    if path is not None and Path(path).is_file():
        antes = Path(path).read_text(encoding="utf-8")
    vista = _leer_vista(path, workspace)
    capturas = [_capturar(cliente, etapa)]
    pedidas = pedido.get("capas_captura") or []
    if isinstance(pedidas, str):
        pedidas = [pedidas]
    for nombre in pedidas:
        capturas.append(_paso(cliente, etapa, "captura.capa", {"capa": nombre, "tamano_maximo": _TAMANO_CAPTURA}))
    capas = _paso(cliente, etapa, "capa.listar", {})
    if antes is not None and Path(path).read_text(encoding="utf-8") != antes:
        raise ErrorEtapa("Revisar modificó el .design.md.")
    return {
        "comando": "revisar",
        "solo_lectura": True,
        "modifico_documento": False,
        "respaldo": None,
        "indicacion": pedido.get("indicacion"),
        "diseno": _resumen_diseno(vista),
        "capturas": capturas,
        "capas": capas,
        "nunca": list(etapa.nunca),
        "design": None if path is None or not Path(path).is_file() else str(path),
        "pedido": (
            "Enumera hallazgos concretos. Cada uno dice qué se ve en la captura y qué parte "
            "del .design.md lo confirma o lo contradice. No dibujes, no muevas capas y no cambies el .kra."
        ),
    }


def _resumen_diseno(vista):
    if not vista:
        return None
    efectivo = vista.get("efectivo") or {}

    def prosa(clave):
        return (efectivo.get(clave) or {}).get("valor")

    return {
        "ruta": vista.get("ruta"),
        "titulo": vista.get("titulo"),
        "tipo": efectivo.get("tipo"),
        "sujeto": prosa("sujeto"),
        "estilo": prosa("estilo"),
        "proporciones": prosa("proporciones"),
        "paleta": efectivo.get("paleta") or [],
        "decisiones": vista.get("decisiones") or [],
    }


def _idea(etapa, **pedido):
    if any(pedido.get(clave) not in (None, "", []) for clave in ("puntos", "svg", "color", "zonas")):
        raise ErrorEtapa("Idea no dibuja trazos, no exporta y no pinta el lienzo.")
    _svg_sin_imagen(pedido.get("svg"))
    cliente = pedido["cliente"]
    grupos = list(pedido.get("grupos") or [])
    toca = bool(pedido.get("preparar_lienzo") or grupos or pedido.get("ancho") or pedido.get("alto"))
    info = None
    if toca or not pedido.get("ruta"):
        info = _propiedades(cliente, etapa)
    workspace = workspace_del_documento(pedido["workspace"], pedido.get("ruta"), info)
    path = _ruta_design(pedido.get("ruta"), info, workspace)
    if path is None:
        raise ErrorEtapa(
            "Indica la ruta del .design.md o abre un .kra guardado en la carpeta de trabajo."
        )
    respaldo = None
    antes = None
    despues = None
    operaciones = []
    if toca:
        if pedido.get("preparar_lienzo") and not grupos:
            grupos = ["Guías", "Dibujo"]
        respaldo = respaldar_si_aplica(info, workspace, pedido.get("momento"))
        antes = _capturar(cliente, etapa)
        ancho = pedido.get("ancho") or (info or {}).get("ancho")
        alto = pedido.get("alto") or (info or {}).get("alto")
        if pedido.get("ancho") or pedido.get("alto"):
            if not ancho or not alto:
                raise ErrorEtapa("Para cambiar el lienzo hacen falta ancho y alto.")
            _paso(cliente, etapa, "documento.redimensionar", {"ancho": int(ancho), "alto": int(alto)})
            operaciones.append("documento.redimensionar")
        for nombre in grupos:
            if str(nombre).lower().startswith("referencia:"):
                _paso(cliente, etapa, "capa.referencia", {"nombre": nombre})
                operaciones.append("capa.referencia")
            else:
                _paso(cliente, etapa, "capa.crear_grupo", {"nombre": nombre})
                operaciones.append("capa.crear_grupo")
        despues = _capturar(cliente, etapa)
    guardado = _guardar_documento(cliente, info) if toca else None
    cambios = {
        clave: valor
        for clave, valor in {
            "titulo": pedido.get("titulo"),
            "tipo": pedido.get("tipo"),
            "lienzo": pedido.get("lienzo"),
            "sujeto": pedido.get("sujeto"),
            "estilo": pedido.get("estilo"),
            "proporciones": pedido.get("proporciones"),
            "referencias": pedido.get("referencias"),
            "pendientes": pedido.get("pendientes"),
            "decision": pedido.get("decision"),
            "fps": pedido.get("fps"),
            "paleta": pedido.get("paleta"),
        }.items()
        if valor not in (None, "", [])
    }
    if pedido.get("master"):
        cambios["master"] = _normalizar_master(pedido["master"])
    crear = bool(pedido.get("crear_master"))
    if cambios.get("master"):
        destino_master = path.parent / cambios["master"]
        if crear or not destino_master.is_file():
            crear = True
    crear_o_actualizar(path, cambios, workspace, pedido.get("momento"), crear_master=crear)
    _cerrar(
        path,
        workspace,
        "/idea",
        grupos,
        respaldo,
        " ".join(str(pedido.get("indicacion") or "actualiza el diseño").split()),
        pedido.get("momento"),
        None,
    )
    return {
        "comando": "idea",
        "respaldo": None if respaldo is None else str(respaldo),
        "captura_antes": antes,
        "captura_despues": despues,
        "operaciones": operaciones,
        "design": str(path),
        "modifico_documento": toca,
        "guardado": None if not guardado else guardado.get("ruta") or guardado.get("archivo"),
        "nunca": list(etapa.nunca),
    }


def _normalizar_master(nombre: str) -> str:
    texto = str(nombre).strip().replace("\\", "/")
    if not texto:
        raise ErrorEtapa("El master necesita un nombre.")
    if "/" in texto or texto.startswith("."):
        if not texto.endswith(".design.md"):
            texto += ".design.md"
        return texto
    base = texto[: -len(".design.md")] if texto.endswith(".design.md") else texto
    if not base.startswith("master-"):
        base = "master-" + base
    return base + ".design.md"
