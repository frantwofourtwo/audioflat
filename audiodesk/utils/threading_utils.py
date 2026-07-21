"""Ejecución de operaciones largas (análisis, procesado, exportación) en un
hilo separado para no bloquear la interfaz gráfica.
"""
from __future__ import annotations

import logging
import traceback
from typing import Any, Callable

from PySide6.QtCore import QThread, Signal

logger = logging.getLogger("audiodesk.utils")


class WorkerThread(QThread):
    """Ejecuta ``fn(*args, **kwargs)`` en un hilo aparte.

    Señales:
        finished_ok(object): emitida con el resultado de ``fn`` si no hubo error.
        failed(str): emitida con el mensaje de error si ``fn`` lanzó una excepción.
        progress(str): mensajes opcionales de progreso (la propia ``fn`` puede
            recibir un callback ``report_progress`` si lo declara como kwarg).
    """

    finished_ok = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, fn: Callable[..., Any], *args, **kwargs):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            if "report_progress" in self._fn.__code__.co_varnames:
                self._kwargs["report_progress"] = self.progress.emit
            result = self._fn(*self._args, **self._kwargs)
            self.finished_ok.emit(result)
        except Exception as exc:  # pragma: no cover - defensivo
            logger.exception("Error en hilo de trabajo")
            self.failed.emit(f"{exc}\n{traceback.format_exc()}")
