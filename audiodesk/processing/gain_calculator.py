"""Calcula la ganancia necesaria para alcanzar el nivel RMS objetivo.

Estrategias soportadas (``settings.strategy``):
    - "equalize":     iguala todos los interlocutores al mismo RMS objetivo.
    - "raise_low":    solo aumenta el volumen del interlocutor más bajo,
                      dejando el resto sin cambios.
    - "lower_high":   solo reduce el volumen del interlocutor más alto.
    - "manual_target": todos los segmentos van a ``settings.target_rms_db``,
                      sin distinción de interlocutor (equivalente a
                      "equalize" pero explícito para la UI).
"""
from __future__ import annotations

from typing import List

import numpy as np

from ..core.segment import Segment


class GainCalculator:
    def __init__(self, settings):
        self.settings = settings

    def calculate(self, segments: List[Segment]) -> None:
        """Calcula y asigna ``gain_db`` a cada segmento (in-place)."""
        if not segments:
            return

        strategy = self.settings.strategy
        target = self.settings.target_rms_db

        if strategy in ("equalize", "manual_target"):
            for seg in segments:
                seg.gain_db = self._clamp(target - seg.rms_db)
            return

        # Para raise_low / lower_high necesitamos el RMS medio por interlocutor.
        speaker_rms = self._avg_rms_by_speaker(segments)
        if not speaker_rms:
            return

        if strategy == "raise_low":
            target_speaker = min(speaker_rms, key=lambda k: speaker_rms[k])
            for seg in segments:
                if seg.speaker_id == target_speaker:
                    seg.gain_db = self._clamp(target - seg.rms_db)
                else:
                    seg.gain_db = 0.0
        elif strategy == "lower_high":
            target_speaker = max(speaker_rms, key=lambda k: speaker_rms[k])
            for seg in segments:
                if seg.speaker_id == target_speaker:
                    seg.gain_db = self._clamp(target - seg.rms_db)
                else:
                    seg.gain_db = 0.0
        else:
            raise ValueError(f"Estrategia de corrección desconocida: {strategy}")

    def _avg_rms_by_speaker(self, segments: List[Segment]) -> dict:
        by_speaker: dict = {}
        for seg in segments:
            by_speaker.setdefault(seg.speaker_id, []).append(seg.rms_db)
        return {k: float(np.mean(v)) for k, v in by_speaker.items()}

    def _clamp(self, gain_db: float) -> float:
        return float(np.clip(gain_db, self.settings.min_gain_db, self.settings.max_gain_db))
