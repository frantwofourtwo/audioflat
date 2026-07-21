"""Localiza los distintos segmentos del audio.

Implementación inicial (v0.1): un algoritmo sencillo basado en el RMS por
ventana comparado contra un umbral, con fusión de huecos cortos y división
de segmentos demasiado largos. Se documenta explícitamente el punto de
extensión para sustituirlo por un algoritmo más avanzado (análisis
espectral o diarización mediante IA) sin tocar el resto del programa: basta
con crear una clase con el mismo método ``detect(features) -> List[Segment]``
y usarla en su lugar desde ``AppController``.
"""
from __future__ import annotations

from typing import List

import numpy as np

from ..core.segment import Segment
from .audio_analyzer import WindowFeatures


class SegmentDetector:
    """Detecta segmentos de actividad sonora a partir de ``WindowFeatures``."""

    def __init__(self, settings):
        self.settings = settings

    def detect(self, features: WindowFeatures) -> List[Segment]:
        active = features.rms_db >= self.settings.rms_threshold_db
        if not np.any(active):
            return []

        hop_s = (features.window_centers[1] - features.window_centers[0]) \
            if features.n_windows > 1 else self.settings.hop_ms / 1000.0

        raw_segments: List[Segment] = []
        seg_start_idx = None
        for i, is_active in enumerate(active):
            if is_active and seg_start_idx is None:
                seg_start_idx = i
            elif not is_active and seg_start_idx is not None:
                raw_segments.append(self._make_segment(features, seg_start_idx, i - 1))
                seg_start_idx = None
        if seg_start_idx is not None:
            raw_segments.append(self._make_segment(features, seg_start_idx, features.n_windows - 1))

        merged = self._merge_close_segments(raw_segments)
        split = self._split_long_segments(merged)
        final = [s for s in split if s.duration >= self.settings.min_segment_duration_s]
        return final

    def _make_segment(self, features: WindowFeatures, i_start: int, i_end: int) -> Segment:
        start = float(features.window_starts[i_start])
        end = float(features.window_starts[i_end]) + (
            features.window_centers[i_start] - features.window_starts[i_start]
        ) * 2
        rms_slice = features.rms_db[i_start:i_end + 1]
        rms_linear = 10.0 ** (rms_slice / 20.0)
        avg_rms_db = 20.0 * np.log10(max(np.sqrt(np.mean(rms_linear ** 2)), 1e-10))
        feat_slice = features.feature_matrix()[i_start:i_end + 1].mean(axis=0)
        return Segment(start=start, end=end, rms_db=float(avg_rms_db), features=list(feat_slice))

    def _merge_close_segments(self, segments: List[Segment]) -> List[Segment]:
        if not segments:
            return []
        merged = [segments[0]]
        for seg in segments[1:]:
            last = merged[-1]
            if seg.start - last.end <= self.settings.merge_gap_s:
                combined_features = None
                if last.features is not None and seg.features is not None:
                    w_last, w_seg = last.duration, seg.duration
                    total = max(w_last + w_seg, 1e-9)
                    combined_features = [
                        (a * w_last + b * w_seg) / total
                        for a, b in zip(last.features, seg.features)
                    ]
                merged[-1] = Segment(
                    start=last.start,
                    end=seg.end,
                    rms_db=(last.rms_db * last.duration + seg.rms_db * seg.duration)
                    / max(last.duration + seg.duration, 1e-9),
                    features=combined_features,
                )
            else:
                merged.append(seg)
        return merged

    def _split_long_segments(self, segments: List[Segment]) -> List[Segment]:
        max_dur = self.settings.max_segment_duration_s
        result: List[Segment] = []
        for seg in segments:
            if seg.duration <= max_dur:
                result.append(seg)
                continue
            n_parts = int(np.ceil(seg.duration / max_dur))
            part_dur = seg.duration / n_parts
            for p in range(n_parts):
                result.append(Segment(
                    start=seg.start + p * part_dur,
                    end=seg.start + (p + 1) * part_dur,
                    rms_db=seg.rms_db,
                    features=seg.features,
                ))
        return result
