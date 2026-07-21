"""Agrupa automáticamente los segmentos similares (interlocutores/fuentes).

Implementación inicial (v0.1): k-means sobre las características de cada
segmento (RMS medio, centroide espectral y, opcionalmente, MFCC), usando
``scipy.cluster.vq``. Es rápido, sencillo y suficiente como primera versión.

Punto de extensión: sustituir por un ``ClusterEngine`` basado en embeddings
de diarización de voz (p. ej. modelos de IA) implementando el mismo método
``cluster(segments) -> None`` (asigna ``speaker_id`` in-place).
"""
from __future__ import annotations

from typing import List

import numpy as np
from scipy.cluster.vq import kmeans2, whiten

from ..core.segment import Segment


class ClusterEngine:
    def __init__(self, settings):
        self.settings = settings

    def cluster(self, segments: List[Segment]) -> None:
        """Asigna ``speaker_id`` a cada segmento, modificando la lista in-place."""
        if not segments:
            return

        n_clusters = max(1, self.settings.n_speakers)

        if len(segments) < n_clusters:
            for i, seg in enumerate(segments):
                seg.speaker_id = i
            return

        feats = np.array([
            seg.features if seg.features is not None else [seg.rms_db, 0.0]
            for seg in segments
        ], dtype=np.float64)

        # Evita divisiones por cero si una columna es constante.
        std = feats.std(axis=0)
        std[std < 1e-9] = 1.0
        normalized = (feats - feats.mean(axis=0)) / std

        try:
            centroids, labels = kmeans2(normalized, n_clusters, minit="++", seed=42)
        except Exception:
            # Fallback determinista y robusto: ordenar por RMS y dividir en
            # n_clusters grupos contiguos (garantiza que siempre funciona).
            order = np.argsort([seg.rms_db for seg in segments])
            labels = np.zeros(len(segments), dtype=int)
            chunk = int(np.ceil(len(segments) / n_clusters))
            for rank, idx in enumerate(order):
                labels[idx] = min(rank // max(chunk, 1), n_clusters - 1)

        # Renombra las etiquetas para que el speaker 0 sea el de mayor RMS
        # medio (suele ser el orador "principal"), por consistencia visual.
        label_avg_rms = {}
        for lbl in set(labels.tolist()):
            rms_values = [segments[i].rms_db for i in range(len(segments)) if labels[i] == lbl]
            label_avg_rms[lbl] = np.mean(rms_values)
        ordered_labels = sorted(label_avg_rms.keys(), key=lambda l: -label_avg_rms[l])
        remap = {old: new for new, old in enumerate(ordered_labels)}

        for seg, lbl in zip(segments, labels):
            seg.speaker_id = remap[int(lbl)]
