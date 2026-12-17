"""Host, puerto y token compartidos por el servidor y el complemento."""

import shutil
from pathlib import Path

import pytest

from krita_assistant_plugin import config

CARPETA = Path(__file__).resolve().parents[1] / ".pytest-tmp"


def test_loopback_y_puerto_por_defecto(monkeypatch):
    monkeypatch.delenv(config.VARIABLE_HOST, raising=False)
    monkeypatch.delenv(config.VARIABLE_PUERTO, raising=False)
    assert config.host_resuelto() == "127.0.0.1"
    assert config.puerto_resuelto() == 47321
    monkeypatch.setenv(config.VARIABLE_HOST, "localhost")
    assert config.host_resuelto() == "127.0.0.1"
    monkeypatch.setenv(config.VARIABLE_HOST, "0.0.0.0")
    with pytest.raises(ValueError):
        config.host_resuelto()
    monkeypatch.setenv(config.VARIABLE_PUERTO, "70000")
    with pytest.raises(ValueError):
        config.puerto_resuelto()


def test_token_de_entorno_o_archivo(monkeypatch):
    carpeta = CARPETA / "token"
    shutil.rmtree(carpeta, ignore_errors=True)
    carpeta.mkdir(parents=True)
    monkeypatch.setenv(config.VARIABLE_HOME, str(carpeta))
    monkeypatch.setenv(config.VARIABLE_TOKEN, "secreto-local-largo")
    assert config.cargar_token(crear=False) == "secreto-local-largo"
    monkeypatch.setenv(config.VARIABLE_TOKEN, "corto")
    with pytest.raises(ValueError):
        config.cargar_token(crear=False)
    monkeypatch.delenv(config.VARIABLE_TOKEN)
    with pytest.raises(ValueError):
        config.cargar_token(crear=False)
    token = config.cargar_token(crear=True)
    assert len(token) >= 16
    assert (carpeta / "token").read_text(encoding="utf-8").strip() == token
    assert config.cargar_token(crear=False) == token
    shutil.rmtree(carpeta, ignore_errors=True)
