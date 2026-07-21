"""Aplica la ganancia calculada sobre las muestras de audio.

Construye una curva de ganancia (una muestra de ganancia por cada muestra
de audio) a partir de la ganancia constante de cada segmento, rellena los
huecos entre segmentos por interpolación y finalmente suaviza toda la curva
con una ventana deslizante (duración configurable en ``settings.fade_ms``)
para evitar saltos bruscos de volumen entre segmentos consecutivos.
"""
from __future__ import annotations

from typing import List

import numpy as np

from ..core.segment import Segment


class GainProcessor:
    def __init__(self, settings):
        self.settings = settings

    def apply(self, samples: np.ndarray, sample_rate: int, segments: List[Segment]) -> np.ndarray:
        """Devuelve una copia de ``samples`` con la ganancia aplicada."""
        n_frames = samples.shape[1]
        gain_curve = self._build_gain_curve(n_frames, sample_rate, segments)
        return (samples * gain_curve[np.newaxis, :]).astype(np.float32)

    def _build_gain_curve(self, n_frames: int, sample_rate: int, segments: List[Segment]) -> np.ndarray:
        gain_linear = np.ones(n_frames, dtype=np.float64)
        if not segments:
            return gain_linear

        ordered = sorted(segments, key=lambda s: s.start)

        # Anclas: (frame, ganancia_lineal) en el centro de cada segmento,
        # más anclas a 0 dB en los extremos y en los huecos largos entre
        # segmentos, para poder interpolar de forma continua.
        anchor_frames = [0]
        anchor_gains = [1.0]

        prev_end_frame = 0
        for seg in ordered:
            start_frame = int(seg.start * sample_rate)
            end_frame = int(seg.end * sample_rate)
            start_frame = max(0, min(start_frame, n_frames - 1))
            end_frame = max(start_frame + 1, min(end_frame, n_frames))
            gain_lin = 10.0 ** (seg.gain_db / 20.0)

            mid_frame = (start_frame + end_frame) // 2
            anchor_frames.append(start_frame)
            anchor_gains.append(gain_lin)
            anchor_frames.append(mid_frame)
            anchor_gains.append(gain_lin)
            anchor_frames.append(end_frame)
            anchor_gains.append(gain_lin)
            prev_end_frame = end_frame

        anchor_frames.append(n_frames - 1)
        anchor_gains.append(1.0)

        # np.interp requiere x estrictamente creciente: eliminamos duplicados
        # conservando el último valor en cada posición repetida.
        frames_arr = np.array(anchor_frames, dtype=np.float64)
        gains_arr = np.array(anchor_gains, dtype=np.float64)
        order = np.argsort(frames_arr, kind="stable")
        frames_arr = frames_arr[order]
        gains_arr = gains_arr[order]
        unique_frames, unique_idx = np.unique(frames_arr, return_index=True)
        gain_curve = np.interp(
            np.arange(n_frames),
            unique_frames,
            gains_arr[unique_idx],
        )

        # Suavizado final con ventana Hann para eliminar cualquier
        # transición residual demasiado brusca (fundidos).
        fade_len = max(3, int(round(self.settings.fade_ms / 1000.0 * sample_rate)))
        if fade_len % 2 == 0:
            fade_len += 1
        if fade_len < n_frames:
            window = np.hanning(fade_len)
            window /= window.sum()
            gain_curve = np.convolve(gain_curve, window, mode="same")

        return gain_curve
