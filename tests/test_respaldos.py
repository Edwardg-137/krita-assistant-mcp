"""Copias en .krita-backups antes de tocar un .kra del workspace."""

from datetime import datetime

import pytest

from krita_assistant_mcp.respaldos import (
    ErrorRespaldo,
    es_kra_del_workspace,
    nombre_respaldo,
    respaldar_archivo,
    respaldar_si_aplica,
)


def test_el_nombre_lleva_el_original_y_la_fecha():
    momento = datetime(2026, 12, 17, 16, 43, 1)
    from pathlib import Path

    assert nombre_respaldo(Path("Zarek-saltar.kra"), momento) == "Zarek-saltar_2026-12-17_16-43-01.kra"


def test_copia_el_kra_antes_de_seguir(tmp_path):
    origen = tmp_path / "Zarek-saltar.kra"
    origen.write_bytes(b"documento")
    momento = datetime(2026, 12, 17, 16, 43, 1)
    destino = respaldar_archivo(origen, tmp_path, momento)
    assert destino.parent == tmp_path / ".krita-backups"
    assert destino.name == "Zarek-saltar_2026-12-17_16-43-01.kra"
    assert destino.read_bytes() == b"documento"
    assert origen.read_bytes() == b"documento"


def test_no_pisa_un_respaldo_del_mismo_segundo(tmp_path):
    origen = tmp_path / "Zarek.kra"
    origen.write_bytes(b"uno")
    momento = datetime(2026, 12, 17, 16, 43, 1)
    primero = respaldar_archivo(origen, tmp_path, momento)
    origen.write_bytes(b"dos")
    segundo = respaldar_archivo(origen, tmp_path, momento)
    assert primero.read_bytes() == b"uno"
    assert segundo.name.startswith("Zarek_2026-12-17_16-43-01-")
    assert segundo.read_bytes() == b"dos"


def test_ignora_lo_que_no_es_un_kra_del_workspace(tmp_path):
    png = tmp_path / "dibujo.png"
    png.write_bytes(b"png")
    assert not es_kra_del_workspace(png, tmp_path)
    assert respaldar_si_aplica({"archivo": None}, tmp_path) is None
    assert respaldar_si_aplica({"archivo": str(png)}, tmp_path) is None
    fuera = tmp_path / "otro"
    fuera.mkdir()
    ajeno = tmp_path.parent / "ajeno-respaldos.kra"
    ajeno.write_bytes(b"kra")
    try:
        assert not es_kra_del_workspace(ajeno, tmp_path)
        with pytest.raises(ErrorRespaldo):
            respaldar_archivo(ajeno, tmp_path)
    finally:
        ajeno.unlink(missing_ok=True)


def test_un_fallo_al_copiar_no_da_un_respaldo_valido(tmp_path, monkeypatch):
    origen = tmp_path / "Zarek.kra"
    origen.write_bytes(b"documento")

    def fallar(*_args, **_kwargs):
        raise OSError("disco lleno")

    monkeypatch.setattr("krita_assistant_mcp.respaldos.shutil.copy2", fallar)
    with pytest.raises(ErrorRespaldo):
        respaldar_archivo(origen, tmp_path)
    assert list((tmp_path / ".krita-backups").glob("*.kra")) == []
