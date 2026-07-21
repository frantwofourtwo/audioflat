"""Representa un fragmento detectado del audio."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Segment:
    """Un fragmento de audio delimitado en el tiempo.

    Attributes:
        start: instante de inicio, en segundos.
        end: instante de fin, en segundos.
        rms_db: nivel RMS medio del segmento, en dBFS.
        speaker_id: identificador del interlocutor/grupo (-1 = sin clasificar).
        gain_db: ganancia (en dB) que se aplicará a este segmento.
        features: vector de características usado por el ClusterEngine
            (rms medio, energía, centroide espectral, mfcc opcional...).
    """

    start: float
    end: float
    rms_db: float = -100.0
    speaker_id: int = -1
    gain_db: float = 0.0
    features: Optional[list] = field(default=None, repr=False)

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def to_dict(self) -> dict:
        return {
            "start": self.start,
            "end": self.end,
            "rms_db": self.rms_db,
            "speaker_id": self.speaker_id,
            "gain_db": self.gain_db,
        }

    def __repr__(self) -> str:  # pragma: no cover - solo para depuración/GUI
        return (f"Segment({self.start:.2f}s-{self.end:.2f}s, "
                f"rms={self.rms_db:.1f}dB, speaker={self.speaker_id}, "
                f"gain={self.gain_db:+.1f}dB)")
