"""Batería de inspección manual: corrida simulada, reporte y filtro."""

import re
from pathlib import Path

import pytest

from krita_assistant_mcp import __version__
from krita_assistant_mcp.animar import animar_estado, reiniciar_animar
from krita_assistant_mcp.etapas import COMANDOS
from krita_assistant_mcp.pruebas_manuales import AdaptadorSimulado, correr, main
from krita_assistant_plugin import __version__ as version_plugin

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _sesion_limpia():
    reiniciar_animar()
    yield
    reiniciar_animar()


def _enlaces(texto):
    return re.findall(r"\[[^\]]*\]\(([^)]+)\)", texto)


def test_la_bateria_simulada_corre_los_quince_y_escribe_el_reporte(tmp_path):
    cliente = AdaptadorSimulado()
    corrida = correr(simulado=True, cliente=cliente, workspace=tmp_path)
    carpeta = Path(corrida["carpeta"])
    reporte = Path(corrida["reporte"])

    assert corrida["comandos"] == list(COMANDOS)
    assert [item["comando"] for item in corrida["resultados"]] == list(COMANDOS)
    assert all(item["estado"] == "ok" for item in corrida["resultados"])
    assert carpeta == tmp_path / ".krita-tests" / carpeta.name
    assert carpeta.name.startswith("corrida_")
    assert reporte == carpeta / "reporte.md"
    assert reporte.is_file()

    texto = reporte.read_text(encoding="utf-8")
    assert ":\\" not in texto
    filas = [
        linea
        for linea in texto.splitlines()
        if linea.startswith("| ") and not linea.startswith("| Comando") and not linea.startswith("| :---")
    ]
    assert len(filas) == 15
    assert texto.count("![antes](capturas/") == 15
    assert texto.count("![después](capturas/") == 15
    for enlace in _enlaces(texto):
        assert not enlace.startswith("http")
        assert (carpeta / enlace).is_file(), enlace

    por_nombre = {item["comando"]: item for item in corrida["resultados"]}
    idea = por_nombre["idea"]
    assert idea["diseno"] == "creado"
    assert idea["respaldos"]
    assert Path(idea["respaldos"][0]).is_file()
    assert ".krita-backups/" in texto
    design_idea = (carpeta / "archivos" / "01_idea.design.md").read_text(encoding="utf-8")
    assert "`/idea`:" in design_idea
    assert "master-zarek.design.md" in design_idea
    assert (carpeta / "archivos" / "master-zarek.design.md").is_file()

    boceto = por_nombre["boceto"]
    assert boceto["diseno"] == "actualizado"
    assert boceto["antes"].read_bytes() != boceto["despues"].read_bytes()
    assert boceto["antes"].read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert "`/boceto`:" in (carpeta / "archivos" / "02_boceto.design.md").read_text(encoding="utf-8")
    assert (carpeta / "archivos" / "02_boceto.kra").is_file()

    assert por_nombre["revisar"]["diseno"] == "sin cambios"
    assert por_nombre["revisar"]["respaldos"] == []
    assert por_nombre["exportar"]["respaldos"] == []
    assert (carpeta / "exportacion" / "13_exportar" / "spritesheet.png").is_file()
    assert (carpeta / "exportacion" / "13_exportar" / "video.mp4").is_file()
    assert "Pausa por token" in por_nombre["animar"]["detalle"]
    assert animar_estado()["estado"] == "sin_sesion"
    assert any(metodo == "trazo.pintar" for metodo, _params in cliente.llamadas)
    assert any(metodo == "vector.anadir" for metodo, _params in cliente.llamadas)


def test_el_filtro_de_comandos_solo_corre_el_subconjunto(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["--simulado", "--comandos", "boceto,huesos"]) == 0
    corridas = list((tmp_path / ".krita-tests").glob("corrida_*"))
    assert len(corridas) == 1
    texto = (corridas[0] / "reporte.md").read_text(encoding="utf-8")
    assert "| boceto |" in texto
    assert "| huesos |" in texto
    assert "| idea |" not in texto
    assert "| animar |" not in texto
    assert (corridas[0] / "archivos" / "02_boceto.kra").is_file()
    assert (corridas[0] / "archivos" / "03_huesos.kra").is_file()
    assert (corridas[0] / "capturas" / "02_boceto_antes.png").is_file()
    assert (corridas[0] / "capturas" / "03_huesos_despues.png").is_file()
    assert not (corridas[0] / "archivos" / "01_idea.kra").exists()
    for enlace in _enlaces(texto):
        assert (corridas[0] / enlace).is_file(), enlace
    salida = capsys.readouterr().out
    assert "boceto: ok" in salida
    assert "huesos: ok" in salida
    assert "idea:" not in salida


def test_el_cliente_inyectado_corre_sin_el_puente_real(tmp_path):
    cliente = AdaptadorSimulado()
    corrida = correr(["lineart"], cliente=cliente, workspace=tmp_path)
    assert corrida["simulado"] is True
    assert corrida["resultados"][0]["estado"] == "ok"
    assert corrida["resultados"][0]["comando"] == "lineart"
    assert any(metodo == "trazo.linea" for metodo, _params in cliente.llamadas)
    assert cliente.llamadas[0][0] == "ping"


def test_un_comando_desconocido_no_crea_la_corrida(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["--simulado", "--comandos", "no-existe"]) == 2
    assert not (tmp_path / ".krita-tests").exists()
    assert "Comando desconocido" in capsys.readouterr().err


def test_la_version_publica_es_1_0_0():
    assert __version__ == "1.0.0"
    assert version_plugin == "1.0.0"
    texto = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "1.0.0"' in texto
    ignorados = (RAIZ / ".gitignore").read_text(encoding="utf-8")
    assert "planeacion/" in ignorados
    assert ".krita-backups/" in ignorados
    assert ".krita-tests/" in ignorados
