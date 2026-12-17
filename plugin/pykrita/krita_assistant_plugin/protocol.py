"""Puente local: un JSON por línea sobre TCP, solo en 127.0.0.1.

Adaptado de KritaPilot (MIT), copyright (c) 2026 KritaPilot contributors.
https://github.com/jowinjohnchemban/kritapilot
El texto de la licencia MIT está en LICENSE.

El hilo del socket autentica y encola. `bombear` corre en el hilo de la
interfaz de Krita: su API no es segura entre hilos. No hay eval ni una
consola remota.
"""

import hmac
import json
import os
import queue
import socket
import threading
import time
import traceback

from .errores import ErrorPuente

MAX_BYTES = 32 * 1024 * 1024
MENSAJE_TOKEN = "token ausente o inválido"


class _Trabajo:
    __slots__ = ("metodo", "params", "listo", "ok", "valor", "error", "cancelado")

    def __init__(self, metodo, params):
        self.metodo = metodo
        self.params = params
        self.listo = threading.Event()
        self.ok = False
        self.valor = None
        self.error = None
        self.cancelado = False


class ServidorPuente:
    def __init__(self, despachar, host="127.0.0.1", puerto=47321, token=None, timeout=180.0, autobombeo=False):
        if host == "localhost":
            host = "127.0.0.1"
        if host != "127.0.0.1":
            raise ValueError("El puente solo puede escuchar en 127.0.0.1.")
        if not isinstance(token, str) or len(token) < 16:
            raise ValueError("El puente necesita un token de al menos 16 caracteres.")
        self._despachar = despachar
        self.host = host
        self.puerto = int(puerto)
        self.token = token
        self._timeout = timeout
        self._autobombeo = autobombeo
        self._cola = queue.Queue()
        self._socket = None
        self._hilo = None
        self._bomba = None
        self._parar = threading.Event()
        self._cupos = threading.BoundedSemaphore(4)
        self._bombeando = False

    @property
    def activo(self):
        return self._hilo is not None and self._hilo.is_alive()

    def start(self) -> int:
        if self.activo:
            return self.puerto
        servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if os.name == "nt":
            # En Windows SO_REUSEADDR deja que otro proceso comparta el puerto.
            servidor.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1)
        else:
            servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            servidor.bind((self.host, self.puerto))
        except OSError as exc:
            servidor.close()
            raise OSError("No se pudo abrir 127.0.0.1:%s (%s)." % (self.puerto, exc)) from exc
        servidor.listen(4)
        servidor.settimeout(0.5)
        self.puerto = servidor.getsockname()[1]
        self._socket = servidor
        self._parar.clear()
        self._hilo = threading.Thread(target=self._aceptar, name="krita-assistant-accept", daemon=True)
        self._hilo.start()
        if self._autobombeo:
            self._bomba = threading.Thread(target=self._buclear, name="krita-assistant-pump", daemon=True)
            self._bomba.start()
        return self.puerto

    def stop(self):
        self._parar.set()
        if self._socket is not None:
            try:
                self._socket.close()
            except OSError:
                pass
        if self._hilo is not None:
            self._hilo.join(timeout=2)
        if self._bomba is not None:
            self._bomba.join(timeout=2)
        self._hilo = None
        self._bomba = None
        self._socket = None

    def bombear(self, presupuesto=0.05):
        """Ejecuta trabajos encolados. En Krita lo llama un QTimer del hilo de la interfaz.

        processEvents durante un trazo puede volver a entrar aquí; un trabajo a la vez.
        """
        if self._bombeando:
            return
        self._bombeando = True
        try:
            limite = time.monotonic() + presupuesto
            while time.monotonic() < limite:
                try:
                    trabajo = self._cola.get_nowait()
                except queue.Empty:
                    return
                if trabajo.cancelado:
                    continue
                try:
                    trabajo.valor = self._despachar(trabajo.metodo, trabajo.params)
                    trabajo.ok = True
                except ErrorPuente as exc:
                    trabajo.error = ("ErrorPuente", str(exc))
                except Exception as exc:
                    traceback.print_exc()
                    trabajo.error = (type(exc).__name__, str(exc))
                finally:
                    trabajo.listo.set()
        finally:
            self._bombeando = False

    def _buclear(self):
        while not self._parar.is_set():
            self.bombear(0.05)
            time.sleep(0.01)

    def _aceptar(self):
        while not self._parar.is_set():
            try:
                conexion, _direccion = self._socket.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            if not self._cupos.acquire(blocking=False):
                conexion.close()
                continue
            threading.Thread(target=self._cliente, args=(conexion,), daemon=True).start()

    def _cliente(self, conexion):
        try:
            conexion.settimeout(self._timeout)
            with conexion, conexion.makefile("rwb") as flujo:
                linea = flujo.readline(MAX_BYTES + 1)
                if not linea:
                    return
                if len(linea) > MAX_BYTES:
                    self._enviar(flujo, _error(None, "BadRequest", "mensaje demasiado grande"))
                    return
                self._enviar(flujo, self._atender(linea))
        except (OSError, ValueError):
            return
        finally:
            self._cupos.release()

    def _atender(self, linea):
        try:
            pedido = json.loads(linea)
        except ValueError:
            return _error(None, "BadRequest", "JSON inválido")
        if not isinstance(pedido, dict):
            return _error(None, "BadRequest", "la petición debe ser un objeto")
        identificador = pedido.get("id")
        if not _token_valido(pedido.get("token"), self.token):
            return _error(identificador, "AuthError", MENSAJE_TOKEN)
        metodo, params = pedido.get("method"), pedido.get("params") or {}
        if not isinstance(metodo, str) or not isinstance(params, dict):
            return _error(identificador, "BadRequest", "hacen falta method (texto) y params (objeto)")
        trabajo = _Trabajo(metodo, params)
        self._cola.put(trabajo)
        if not trabajo.listo.wait(self._timeout):
            trabajo.cancelado = True
            return _error(identificador, "Timeout", "Krita no respondió a tiempo. ¿Hay un diálogo modal abierto?")
        if trabajo.ok:
            return {"id": identificador, "ok": True, "result": trabajo.valor}
        tipo, mensaje = trabajo.error
        return _error(identificador, tipo, mensaje)

    @staticmethod
    def _enviar(flujo, obj):
        try:
            datos = json.dumps(obj, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            datos = json.dumps(_error(obj.get("id") if isinstance(obj, dict) else None, "SerializationError", str(exc)))
        flujo.write(datos.encode("utf-8") + b"\n")
        flujo.flush()


def _token_valido(recibido, esperado) -> bool:
    if not isinstance(recibido, str) or not isinstance(esperado, str):
        return False
    try:
        return hmac.compare_digest(recibido.encode("utf-8"), esperado.encode("utf-8"))
    except (TypeError, ValueError):
        return False


def _error(identificador, tipo, mensaje):
    return {"id": identificador, "ok": False, "error": {"tipo": tipo, "mensaje": mensaje}}
