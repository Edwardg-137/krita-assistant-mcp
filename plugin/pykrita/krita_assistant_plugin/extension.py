"""Extensión de Krita: abre el puente y lo bombea en el hilo de la interfaz."""

import sys
import traceback

from krita import Extension, Krita

try:
    from PyQt6.QtCore import QTimer
except ImportError:
    from PyQt5.QtCore import QTimer

from .config import cargar_token, host_resuelto, puerto_resuelto
from .ops import despachar
from .protocol import ServidorPuente


def _log(mensaje):
    print("[asistente-krita] " + mensaje, file=sys.stderr)


class AsistenteKrita(Extension):
    def __init__(self, parent):
        super().__init__(parent)
        self.servidor = None
        self.temporizador = None
        self.ultimo_error = None

    def setup(self):
        self.iniciar()
        QTimer.singleShot(1500, self.anunciar)

    def createActions(self, window):
        accion = window.createAction(
            "krita_assistant_estado",
            "Asistente de Krita: estado del puente",
            "tools/scripts",
        )
        accion.triggered.connect(self.anunciar)

    def iniciar(self):
        if self.servidor is not None and self.servidor.activo:
            return True
        try:
            self.servidor = ServidorPuente(
                despachar,
                host=host_resuelto(),
                puerto=puerto_resuelto(),
                token=cargar_token(crear=True),
            )
            self.servidor.start()
            self.ultimo_error = None
            _log("escuchando en %s:%d" % (self.servidor.host, self.servidor.puerto))
        except Exception as exc:
            _log("no se pudo iniciar el puente:\n" + traceback.format_exc())
            self.servidor = None
            self.ultimo_error = str(exc)
            return False
        self.temporizador = QTimer(self)
        self.temporizador.timeout.connect(lambda: self.servidor and self.servidor.bombear())
        self.temporizador.start(15)
        return True

    def anunciar(self):
        if self.servidor is not None and self.servidor.activo:
            texto = "Asistente de Krita escuchando en %s:%d." % (self.servidor.host, self.servidor.puerto)
        else:
            texto = "Asistente de Krita detenido. %s" % (self.ultimo_error or "")
        _log(texto.strip())
        ventana = Krita.instance().activeWindow()
        if ventana is None:
            return
        try:
            ventana.qwindow().statusBar().showMessage(texto, 8000)
        except Exception:
            _log("no se pudo mostrar el estado en la barra.")


def registrar():
    Krita.instance().addExtension(AsistenteKrita(Krita.instance()))
