"""Calcula el RMS, los picos, las estadísticas generales y las
características espectrales necesarias para la detección de segmentos.

El audio se divide en pequeñas ventanas temporales (por defecto 30 ms,
configurable entre 20 y 50 ms) con solape. Para cada ventana se calcula:
    - RMS (en dBFS) y energía
    - Pico máximo
    - Centroide espectral (vía FFT) y, si se activa, coeficientes MFCC

Esta clase NO decide dónde empiezan/terminan los segmentos ni a qué
interlocutor pertenecen: eso corresponde a ``SegmentDetector`` y
``ClusterEngine`` respectivamente. Su única responsabilidad es el análisis
numérico de bajo nivel.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
from scipy.fft import dct as _scipy_dct

_EPS = 1e-10


@dataclass
class WindowFeatures:
    """Resultado del análisis por ventanas, listo para el resto del pipeline."""

    window_starts: np.ndarray      # segundos, inicio de cada ventana
    window_centers: np.ndarray     # segundos, centro de cada ventana
    rms_db: np.ndarray             # dBFS por ventana
    peak_db: np.ndarray            # dBFS por ventana
    energy: np.ndarray             # energía (suma de cuadrados) por ventana
    spectral_centroid: np.ndarray  # Hz, por ventana
    mfcc: Optional[np.ndarray] = None  # (n_windows, n_mfcc) si use_mfcc=True

    # estadísticas globales
    global_rms_db: float = -100.0
    global_peak_db: float = -100.0

    @property
    def n_windows(self) -> int:
        return len(self.window_starts)

    def feature_matrix(self) -> np.ndarray:
        """Matriz de características por ventana, usada por ClusterEngine.

        Combina RMS, centroide espectral (normalizado) y, si está
        disponible, los MFCC.
        """
        cols = [self.rms_db.reshape(-1, 1), self.spectral_centroid.reshape(-1, 1)]
        if self.mfcc is not None:
            cols.append(self.mfcc)
        return np.hstack(cols)


class AudioAnalyzer:
    """Realiza el análisis por ventanas de una señal PCM ya decodificada."""

    def __init__(self, settings):
        self.settings = settings

    def analyze(self, samples: np.ndarray, sample_rate: int) -> WindowFeatures:
        """Analiza ``samples`` (channels, n_frames) -> mono internamente."""
        mono = samples.mean(axis=0) if samples.ndim > 1 else samples
        n_frames = mono.shape[0]

        window_len = max(1, int(round(self.settings.window_ms / 1000.0 * sample_rate)))
        hop_len = max(1, int(round(self.settings.hop_ms / 1000.0 * sample_rate)))

        window_fn = np.hanning(window_len)

        starts = list(range(0, max(1, n_frames - window_len + 1), hop_len))
        if not starts:
            starts = [0]

        n_windows = len(starts)
        rms_db = np.empty(n_windows, dtype=np.float64)
        peak_db = np.empty(n_windows, dtype=np.float64)
        energy = np.empty(n_windows, dtype=np.float64)
        centroid = np.empty(n_windows, dtype=np.float64)
        mfcc_mat = np.empty((n_windows, self.settings.n_mfcc)) if self.settings.use_mfcc else None

        mel_fb = None
        if self.settings.use_mfcc:
            mel_fb = _mel_filterbank(sample_rate, window_len, n_mels=26)

        for i, s in enumerate(starts):
            e = min(s + window_len, n_frames)
            chunk = mono[s:e]
            if len(chunk) < window_len:
                chunk = np.pad(chunk, (0, window_len - len(chunk)))
            windowed = chunk * window_fn

            rms = np.sqrt(np.mean(windowed ** 2) + _EPS)
            rms_db[i] = 20.0 * np.log10(max(rms, _EPS))
            peak_db[i] = 20.0 * np.log10(max(np.max(np.abs(chunk)), _EPS))
            energy[i] = float(np.sum(windowed ** 2))

            spectrum = np.abs(np.fft.rfft(windowed))
            freqs = np.fft.rfftfreq(window_len, d=1.0 / sample_rate)
            total = np.sum(spectrum) + _EPS
            centroid[i] = float(np.sum(freqs * spectrum) / total)

            if self.settings.use_mfcc:
                power_spec = (spectrum ** 2) / window_len
                mel_energies = mel_fb @ power_spec
                log_mel = np.log(mel_energies + _EPS)
                mfcc_full = _scipy_dct(log_mel, type=2, norm="ortho")
                mfcc_mat[i] = mfcc_full[: self.settings.n_mfcc]

        window_starts = np.array(starts, dtype=np.float64) / sample_rate
        window_centers = window_starts + (window_len / 2.0) / sample_rate

        global_rms = np.sqrt(np.mean(mono.astype(np.float64) ** 2) + _EPS)
        global_peak = np.max(np.abs(mono)) if n_frames else _EPS

        return WindowFeatures(
            window_starts=window_starts,
            window_centers=window_centers,
            rms_db=rms_db,
            peak_db=peak_db,
            energy=energy,
            spectral_centroid=centroid,
            mfcc=mfcc_mat,
            global_rms_db=20.0 * np.log10(max(global_rms, _EPS)),
            global_peak_db=20.0 * np.log10(max(global_peak, _EPS)),
        )


def _mel_filterbank(sample_rate: int, n_fft: int, n_mels: int = 26) -> np.ndarray:
    """Banco de filtros mel simple (sin dependencias externas tipo librosa)."""

    def hz_to_mel(f):
        return 2595.0 * np.log10(1.0 + f / 700.0)

    def mel_to_hz(m):
        return 700.0 * (10 ** (m / 2595.0) - 1.0)

    n_freqs = n_fft // 2 + 1
    fmin, fmax = 0.0, sample_rate / 2.0
    mel_points = np.linspace(hz_to_mel(fmin), hz_to_mel(fmax), n_mels + 2)
    hz_points = mel_to_hz(mel_points)
    bin_points = np.floor((n_fft + 1) * hz_points / sample_rate).astype(int)
    bin_points = np.clip(bin_points, 0, n_freqs - 1)

    fb = np.zeros((n_mels, n_freqs))
    for m in range(1, n_mels + 1):
        left, center, right = bin_points[m - 1], bin_points[m], bin_points[m + 1]
        if center == left:
            center += 1
        if right == center:
            right += 1
        for k in range(left, min(center, n_freqs)):
            fb[m - 1, k] = (k - left) / max(1, (center - left))
        for k in range(center, min(right, n_freqs)):
            fb[m - 1, k] = (right - k) / max(1, (right - center))
    return fb
