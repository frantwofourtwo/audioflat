"""Codifica y guarda el resultado final en WAV, MP3, OGG o FLAC.

Al igual que ``AudioDecoder``, es la única clase (junto a ella) que conoce
la existencia de FFmpeg/PyAV.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

import av

logger = logging.getLogger("audiodesk.ffmpeg_backend")

_CODEC_BY_FORMAT = {
    "wav": ("pcm_s16le", "wav"),
    "flac": ("flac", "flac"),
    "mp3": ("libmp3lame", "mp3"),
    "ogg": ("libvorbis", "ogg"),
}

# Nombres de codificador alternativos por si el binario de FFmpeg empaquetado
# con PyAV no incluye la variante "lib*" (p. ej. usa el códec nativo "vorbis"
# en lugar de "libvorbis", o "mp3" en lugar de "libmp3lame").
_CODEC_FALLBACKS = {
    "libvorbis": "vorbis",
    "libmp3lame": "mp3",
}


class Exporter:
    """Encapsula la escritura del audio final mediante FFmpeg."""

    def export(self, samples: np.ndarray, sample_rate: int, path: str, settings) -> None:
        """Guarda ``samples`` (channels, n_frames) float32 en ``path``.

        El formato se determina por ``settings.output_format`` (o por la
        extensión de ``path`` si coincide con un formato soportado).
        """
        fmt = self._resolve_format(path, settings.output_format)
        codec_name, container_fmt = _CODEC_BY_FORMAT[fmt]

        path = str(Path(path).with_suffix(f".{container_fmt}"))
        channels = samples.shape[0]
        layout = "stereo" if channels >= 2 else "mono"

        with av.open(path, mode="w") as out_container:
            try:
                stream = out_container.add_stream(codec_name, rate=sample_rate)
            except Exception:
                fallback_name = _CODEC_FALLBACKS.get(codec_name)
                if fallback_name is None:
                    raise
                logger.warning("Codificador '%s' no disponible, usando '%s'", codec_name, fallback_name)
                stream = out_container.add_stream(fallback_name, rate=sample_rate)
                codec_name = fallback_name
            stream.layout = layout
            if codec_name in ("mp3", "libmp3lame", "vorbis", "libvorbis"):
                bitrate = getattr(settings, "output_bitrate_kbps", 192)
                stream.bit_rate = int(bitrate * 1000)
            if codec_name == "vorbis":
                # El codificador nativo "vorbis" de FFmpeg está marcado como
                # experimental; hay que permitirlo explícitamente.
                stream.codec_context.options = {"strict": "experimental"}

            # PyAV espera float32 no planar para 'fltp'->codec o s16 para pcm.
            sample_fmt = "s16" if codec_name == "pcm_s16le" else "fltp"
            resampler = av.AudioResampler(format=sample_fmt, layout=layout, rate=sample_rate)

            frame = av.AudioFrame.from_ndarray(
                np.ascontiguousarray(samples.astype(np.float32)),
                format="fltp",
                layout=layout,
            )
            frame.sample_rate = sample_rate

            for resampled in resampler.resample(frame):
                for packet in stream.encode(resampled):
                    out_container.mux(packet)
            for resampled in resampler.resample(None):
                for packet in stream.encode(resampled):
                    out_container.mux(packet)
            # flush del codificador
            for packet in stream.encode(None):
                out_container.mux(packet)

        logger.info("Archivo exportado: %s (%s, %d Hz)", path, fmt, sample_rate)

    @staticmethod
    def _resolve_format(path: str, configured_format: str) -> str:
        ext = Path(path).suffix.lstrip(".").lower()
        if ext in _CODEC_BY_FORMAT:
            return ext
        if configured_format in _CODEC_BY_FORMAT:
            return configured_format
        raise ValueError(f"Formato de salida no soportado: {configured_format}")
