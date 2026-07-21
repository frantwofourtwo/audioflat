"""Reproducción de audio para la GUI (comparar original vs. corregido).

Usa ``sounddevice`` para reproducir directamente los arrays numpy que
entrega el ``AppController``. Si la librería o el hardware de audio no
están disponibles (p. ej. en un entorno sin tarjeta de sonido), la
reproducción se deshabilita de forma segura sin romper el resto de la GUI.
"""
from __future__ import annotations

import logging
from typing import Optional

import numpy as np

logger = logging.getLogger("audiodesk.gui")

try:
    import sounddevice as sd
    _SD_AVAILABLE = True
except Exception as exc:  # pragma: no cover
    sd = None
    _SD_AVAILABLE = False
    logger.warning("sounddevice no disponible, la reproducción quedará deshabilitada: %s", exc)


class PlaybackController:
    """Envoltorio simple sobre sounddevice para reproducir/parar audio."""

    @property
    def available(self) -> bool:
        return _SD_AVAILABLE

    def play(self, samples: np.ndarray, sample_rate: int) -> None:
        if not _SD_AVAILABLE:
            logger.warning("Reproducción no disponible (sounddevice no instalado).")
            return
        # sounddevice espera (n_frames, n_channels)
        audio = samples.T.astype(np.float32)
        sd.stop()
        sd.play(audio, samplerate=sample_rate)

    def stop(self) -> None:
        if _SD_AVAILABLE:
            sd.stop()
