"""AudioFile: exclusivamente abrir, cerrar, leer muestras y guardar el resultado.

Esta clase NO realiza ningún análisis. Delega la decodificación real en
``AudioDecoder`` y la codificación/guardado en ``Exporter`` (ambas en la
capa ``ffmpeg_backend``), de forma que esta clase permanece agnóstica del
formato/códec concreto.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np


@dataclass
class AudioFile:
    path: Optional[str] = None
    samples: Optional[np.ndarray] = None   # shape (n_channels, n_frames), float32 [-1, 1]
    sample_rate: int = 44100
    channels: int = 2
    is_open: bool = False

    @property
    def duration(self) -> float:
        if self.samples is None or self.sample_rate == 0:
            return 0.0
        return self.samples.shape[1] / float(self.sample_rate)

    @property
    def n_frames(self) -> int:
        return 0 if self.samples is None else self.samples.shape[1]

    def open(self, path: str, decoder) -> None:
        """Abre ``path`` usando el ``AudioDecoder`` proporcionado."""
        samples, sample_rate, channels = decoder.decode(path)
        self.path = path
        self.samples = samples
        self.sample_rate = sample_rate
        self.channels = channels
        self.is_open = True

    def read_samples(self, start_frame: int = 0, end_frame: Optional[int] = None) -> np.ndarray:
        """Devuelve una copia de las muestras solicitadas (todas las pistas)."""
        if self.samples is None:
            raise RuntimeError("No hay ningún archivo de audio abierto.")
        end_frame = self.n_frames if end_frame is None else end_frame
        return self.samples[:, start_frame:end_frame].copy()

    def replace_samples(self, samples: np.ndarray) -> None:
        """Sustituye el buffer completo (usado tras aplicar la ganancia)."""
        self.samples = samples

    def close(self) -> None:
        self.samples = None
        self.path = None
        self.is_open = False

    def save(self, path: str, exporter, settings) -> None:
        """Guarda el resultado final usando el ``Exporter`` proporcionado."""
        if self.samples is None:
            raise RuntimeError("No hay muestras que guardar.")
        exporter.export(self.samples, self.sample_rate, path, settings)
