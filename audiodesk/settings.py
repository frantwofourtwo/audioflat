"""Parámetros configurables de toda la aplicación."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
import json
from pathlib import Path


@dataclass
class Settings:
    """Almacena todos los parámetros configurables del programa.

    Estos valores se usan tanto en el análisis (detección de segmentos,
    clustering) como en el procesado (ganancia, fundidos) y la exportación.
    """

    # --- Análisis de ventanas ---
    window_ms: float = 30.0          # duración de cada ventana de análisis (20-50 ms recomendado)
    hop_ms: float = 15.0             # salto entre ventanas (solape)

    # --- Detección de segmentos ---
    rms_threshold_db: float = -40.0  # umbral mínimo de RMS (en dBFS) para considerar que hay señal
    min_segment_duration_s: float = 0.35   # duración mínima de un segmento
    max_segment_duration_s: float = 30.0   # duración máxima antes de forzar un corte
    merge_gap_s: float = 0.25        # huecos de silencio menores que esto se fusionan con el segmento

    # --- Clustering ---
    n_speakers: int = 2              # número de interlocutores/fuentes a separar
    use_mfcc: bool = False           # activar características MFCC (más robusto, más lento)
    n_mfcc: int = 13

    # --- Ganancia / corrección ---
    target_rms_db: float = -20.0     # nivel RMS objetivo
    max_gain_db: float = 18.0        # ganancia máxima permitida (evita amplificar ruido)
    min_gain_db: float = -18.0
    fade_ms: float = 25.0            # duración del fundido entre segmentos consecutivos
    strategy: str = "equalize"       # equalize | raise_low | lower_high | manual_target

    # --- Exportación ---
    output_format: str = "wav"       # wav | mp3 | ogg | flac
    output_bitrate_kbps: int = 192   # solo aplica a formatos con pérdida (mp3/ogg)
    output_sample_rate: int = 44100
    output_channels: int = 2

    # --- Decodificación interna ---
    internal_sample_rate: int = 44100
    internal_channels: int = 2

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Settings":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(data)
