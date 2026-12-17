"""Protocolo del puente con un despacho falso, sin abrir Krita."""

import json
import socket

import pytest

from krita_assistant_mcp.puente import ClientePuente, ErrorKrita
from krita_assistant_plugin.errores import ErrorPuente
from krita_assistant_plugin.protocol import ServidorPuente


TOKEN = "token-de-prueba-etapa-1"


@pytest.fixture
def puente():
    llamadas = []

    def despachar(metodo, params):
        llamadas.append((metodo, params))
        if metodo == "fallar":
            raise ErrorPuente("No hay un documento activo en Krita.")
        return {"metodo": metodo, "params": params}

    servidor = ServidorPuente(despachar, token=TOKEN, puerto=0, autobombeo=True, timeout=5)
    puerto = servidor.start()
    try:
        yield servidor, puerto, llamadas
    finally:
        servidor.stop()


def _crudo(puerto, pedido):
    with socket.create_connection(("127.0.0.1", puerto), timeout=5) as conexion:
        conexion.settimeout(5)
        conexion.sendall(json.dumps(pedido).encode("utf-8") + b"\n")
        linea = conexion.makefile("rb").readline()
    return json.loads(linea)


def test_roundtrip_con_el_cliente(puente):
    _servidor, puerto, llamadas = puente
    cliente = ClientePuente("127.0.0.1", puerto, TOKEN, timeout=5)
    assert cliente.llamar("ping", {}) == {"metodo": "ping", "params": {}}
    assert llamadas == [("ping", {})]


def test_rechaza_token_invalido_y_ausente(puente):
    _servidor, puerto, llamadas = puente
    invalido = ClientePuente("127.0.0.1", puerto, "otro-token-distinto", timeout=5)
    with pytest.raises(ErrorKrita) as error_invalido:
        invalido.llamar("ping", {})
    assert error_invalido.value.tipo == "AuthError"
    assert "token" in str(error_invalido.value)

    sin_token = _crudo(puerto, {"id": 7, "method": "ping", "params": {}})
    assert sin_token["ok"] is False
    assert sin_token["error"]["tipo"] == "AuthError"
    assert sin_token["error"]["mensaje"] == "token ausente o inválido"
    assert llamadas == []


def test_el_error_de_krita_no_tumba_el_puente(puente):
    _servidor, puerto, llamadas = puente
    cliente = ClientePuente("127.0.0.1", puerto, TOKEN, timeout=5)
    with pytest.raises(ErrorKrita) as error:
        cliente.llamar("fallar", {})
    assert "documento" in str(error.value)
    assert cliente.llamar("ping", {})["metodo"] == "ping"
    assert [nombre for nombre, _params in llamadas] == ["fallar", "ping"]


def test_solo_escucha_en_loopback():
    with pytest.raises(ValueError):
        ServidorPuente(lambda *_: None, host="0.0.0.0", token=TOKEN, puerto=0)
