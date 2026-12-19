"""<trabajo>.design.md, el master y la precedencia. No se borran decisiones."""

from datetime import datetime

from krita_assistant_mcp.diseno import (
    crear_o_actualizar,
    leer,
    linea_registro,
    precedencia,
    registrar_accion,
    valor,
)


def test_precedencia_prompt_trabajo_master_defecto():
    assert precedencia("acuarela", "tinta", "línea fina", "dibujo") == ("acuarela", "prompt")
    assert precedencia(None, "tinta", "línea fina", "dibujo") == ("tinta", "trabajo")
    assert precedencia("  ", "", "línea fina", "dibujo") == ("línea fina", "master")
    assert precedencia(None, None, None, "dibujo") == ("dibujo", "defecto")


def test_crea_hereda_y_no_borra_decisiones_ni_texto_manual(tmp_path):
    master = tmp_path / "master-zarek.design.md"
    crear_o_actualizar(
        master,
        {"titulo": "Zarek", "sujeto": "Capa roja y ojos verdes.", "estilo": "Línea fina de serie."},
        workspace=tmp_path,
    )
    trabajo = tmp_path / "Zarek-saltar.design.md"
    crear_o_actualizar(
        trabajo,
        {"master": "master-zarek.design.md", "tipo": "animación", "lienzo": "1920 × 1080, 300 ppp"},
        workspace=tmp_path,
    )
    texto = trabajo.read_text(encoding="utf-8")
    texto = texto.replace("## Sujeto\n", "## Sujeto\nOjos verdes, editado a mano.\n", 1)
    texto = texto.replace(
        "- YYYY-MM-DD: qué se decidió y por qué.",
        "- YYYY-MM-DD: qué se decidió y por qué.\n- 2026-12-17: la capa de tinta no se toca.",
        1,
    )
    trabajo.write_text(texto, encoding="utf-8")

    crear_o_actualizar(
        trabajo,
        {
            "estilo": "Tinta gruesa solo en este salto.",
            "decision": "2026-12-17: el fondo queda en silencio.",
            "pinceles": {"tinta": {"preset": ""}},
        },
        workspace=tmp_path,
    )
    crudo = trabajo.read_text(encoding="utf-8")
    assert "Ojos verdes, editado a mano." in crudo
    assert "2026-12-17: la capa de tinta no se toca." in crudo
    assert "2026-12-17: el fondo queda en silencio." in crudo
    assert "Tinta gruesa solo en este salto." in crudo
    assert "- master: master-zarek.design.md" in crudo

    datos = leer(trabajo, tmp_path)
    assert datos["efectivo"]["estilo"]["valor"] == "Tinta gruesa solo en este salto."
    assert datos["efectivo"]["estilo"]["origen"] == "trabajo"
    assert datos["efectivo"]["sujeto"]["valor"] == "Ojos verdes, editado a mano."
    assert datos["maestro"]["ruta"].endswith("master-zarek.design.md")
    master_texto = (tmp_path / "master-zarek.design.md").read_text(encoding="utf-8")
    assert "Zarek-saltar.design.md" not in master_texto
    assert "Línea fina de serie." in master_texto

    crear_o_actualizar(trabajo, {"estilo": ""}, workspace=tmp_path)
    heredado = leer(trabajo, tmp_path)
    assert heredado["efectivo"]["estilo"]["valor"] == "Línea fina de serie."
    assert heredado["efectivo"]["estilo"]["origen"] == "master"
    assert heredado["efectivo"]["pinceles"]["tinta"]["preset"] == "d)_Ink-3_Gpen"
    assert heredado["efectivo"]["pinceles"]["tinta"]["origen"] == "master"
    assert valor("estilo", prompt="acuarela", trabajo=heredado) == ("acuarela", "prompt")
    assert "la capa de tinta no se toca." in trabajo.read_text(encoding="utf-8")


def test_el_registro_no_toca_decisiones(tmp_path):
    trabajo = tmp_path / "Zarek-saltar.design.md"
    crear_o_actualizar(trabajo, {"decision": "2026-12-17: se queda."}, workspace=tmp_path)
    antes = trabajo.read_text(encoding="utf-8").split("## Decisiones", 1)[1].split("## Registro", 1)[0]
    momento = datetime(2026, 12, 17, 16, 43)
    registrar_accion(
        trabajo,
        "trazo.linea",
        ["Tinta"],
        ".krita-backups/Zarek-saltar_2026-12-17_16-43-00.kra",
        momento=momento,
        workspace=tmp_path,
    )
    crudo = trabajo.read_text(encoding="utf-8")
    despues = crudo.split("## Decisiones", 1)[1].split("## Registro", 1)[0]
    assert antes == despues
    assert "2026-12-17: se queda." in crudo
    assert linea_registro(
        momento,
        "trazo.linea",
        ["Tinta"],
        ".krita-backups/Zarek-saltar_2026-12-17_16-43-00.kra",
    ).lstrip("- ") in crudo or "- 2026-12-17 16:43 — `trazo.linea`:" in crudo
    assert "capas Tinta" in crudo
    assert ".krita-backups/Zarek-saltar_2026-12-17_16-43-00.kra" in crudo


def test_una_seccion_escrita_a_mano_sobrevive_al_actualizar(tmp_path):
    trabajo = tmp_path / "Zarek-saltar.design.md"
    crear_o_actualizar(trabajo, workspace=tmp_path)
    crudo = trabajo.read_text(encoding="utf-8")
    crudo = crudo.replace("## Pendientes\n", "## Notas del artista\nEsto lo escribió el usuario.\n\n## Pendientes\n", 1)
    trabajo.write_text(crudo, encoding="utf-8")
    crear_o_actualizar(trabajo, {"proporciones": "Siete cabezas."}, workspace=tmp_path)
    assert "Esto lo escribió el usuario." in trabajo.read_text(encoding="utf-8")
    assert "Siete cabezas." in trabajo.read_text(encoding="utf-8")
