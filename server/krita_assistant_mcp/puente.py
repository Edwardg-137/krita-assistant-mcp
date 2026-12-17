"""Cliente del puente de Krita. Una petición JSON por conexión, solo a 127.0.0.1."""

import itertools
import json
import socket

MAX_BYTES = 32 * 1024 * 1024


class ErrorKrita(RuntimeError):
    def __init__(self, mensaje: str, tipo: str = "Error"):
        super().__init__(mensaje)
        self.tipo = tipo


class ClientePuente:
    def __init__(self, host: str, puerto: int, token: str, timeout: float = 180.0):
        if host != "127.0.0.1":
            raise ValueError("El cliente solo se conecta a 127.0.0.1.")
        self.host = host
        self.puerto = int(puerto)
        self.token = token
        self.timeout = timeout
        self._ids = itertools.count(1)

    def llamar(self, metodo: str, params: dict | None = None):
        identificador = next(self._ids)
        pedido = {"id": identificador, "token": self.token, "method": metodo, "params": params or {}}
        try:
            with socket.create_connection((self.host, self.puerto), timeout=5) as conexion:
                conexion.settimeout(self.timeout)
                conexion.sendall(json.dumps(pedido, ensure_ascii=False).encode("utf-8") + b"\n")
                with conexion.makefile("rb") as flujo:
                    linea = flujo.readline(MAX_BYTES + 1)
        except (ConnectionRefusedError, socket.timeout, OSError) as exc:
            raise ErrorKrita(
                "No hay conexión con Krita en %s:%d (%s). Abre Krita, activa el complemento "
                "Asistente de Krita y comprueba que el puerto y el token coinciden."
                % (self.host, self.puerto, exc),
                "Conexion",
            ) from exc
        if not linea or len(linea) > MAX_BYTES:
            raise ErrorKrita("Krita cerró el puente sin una respuesta completa.", "Conexion")
        try:
            respuesta = json.loads(linea)
        except ValueError as exc:
            raise ErrorKrita("La respuesta del puente no es JSON.", "BadRequest") from exc
        if respuesta.get("id") not in (identificador, None):
            raise ErrorKrita("La respuesta del puente no corresponde a la petición.", "BadRequest")
        if not respuesta.get("ok"):
            error = respuesta.get("error") or {}
            raise ErrorKrita(
                str(error.get("mensaje") or "Error del puente."),
                str(error.get("tipo") or "Error"),
            )
        return respuesta.get("result")
