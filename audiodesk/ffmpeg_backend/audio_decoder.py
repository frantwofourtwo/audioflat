"""Encapsula por completo FFmpeg para la decodificación de audio.

Utiliza PyAV, que enlaza directamente con:
    - libavformat  -> apertura de archivos y detección automática de formato
    - libavcodec   -> decodificación
    - libswresample -> remuestreo/conversión a un PCM interno común
    - libavutil    -> utilidades auxiliares

Ninguna otra parte del programa (ni siquiera ``AudioFile``) importa ``av``
directamente: todo pasa por esta clase. Si en el futuro se cambiase de
biblioteca de audio, solo este archivo (y ``exporter.py``) tendrían que
modificarse.
"""
from __future__ import annotations

import logging
from typing import Tuple

import numpy as np

try:
    import av
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "El paquete 'av' (PyAV) es obligatorio para decodificar audio. "
        "Instálalo con: pip install av"
    ) from exc

logger = logging.getLogger("audiodesk.ffmpeg_backend")


class AudioDecoder:
    """Decodifica cualquier archivo soportado por FFmpeg a PCM float32 interno."""

    def __init__(self, target_sample_rate: int = 44100, target_channels: int = 2):
        self.target_sample_rate = target_sample_rate
        self.target_channels = target_channels

    def probe(self, path: str) -> dict:
        """Devuelve metadatos básicos sin decodificar todo el archivo."""
        with av.open(path) as container:
            stream = self._audio_stream(container)
            return {
                "duration_s": float(container.duration or 0) / av.time_base,
                "sample_rate": stream.codec_context.sample_rate,
                "channels": stream.codec_context.channels,
                "codec": stream.codec_context.name,
                "format": container.format.name,
            }

    def decode(self, path: str) -> Tuple[np.ndarray, int, int]:
        """Abre, detecta formato/códec, decodifica y remuestrea a PCM interno.

        Returns:
            (samples, sample_rate, channels) donde samples tiene forma
            (channels, n_frames) en float32 con rango [-1, 1].
        """
        layout = "stereo" if self.target_channels == 2 else "mono"

        with av.open(path) as container:
            in_stream = self._audio_stream(container)

            resampler = av.AudioResampler(
                format="fltp",
                layout=layout,
                rate=self.target_sample_rate,
            )

            chunks = []
            for frame in container.decode(in_stream):
                for out_frame in resampler.resample(frame):
                    chunks.append(out_frame.to_ndarray())

            # flush del remuestreador
            for out_frame in resampler.resample(None):
                chunks.append(out_frame.to_ndarray())

        if not chunks:
            samples = np.zeros((self.target_channels, 0), dtype=np.float32)
        else:
            samples = np.concatenate(chunks, axis=1).astype(np.float32)

        logger.info("Decodificado '%s': %d canales, %d muestras, %d Hz",
                    path, samples.shape[0], samples.shape[1], self.target_sample_rate)
        return samples, self.target_sample_rate, samples.shape[0]

    @staticmethod
    def _audio_stream(container) -> "av.stream.Stream":
        if not container.streams.audio:
            raise ValueError("El archivo no contiene ninguna pista de audio.")
        return container.streams.audio[0]
