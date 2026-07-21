"""Controlador de la aplicación.

La interfaz gráfica NUNCA accede directamente a FFmpeg ni a las clases de
análisis/procesado: todo pasa por ``AppController``. Esto desacopla la GUI
del resto del programa. Si en el futuro se cambia FFmpeg por otra
biblioteca, o el algoritmo de segmentación/clustering por uno basado en IA,
solo hay que sustituir la implementación interna aquí (o inyectar otra
clase con la misma interfaz) sin tocar ni una línea de la GUI.
"""
from __future__ import annotations

import copy
import logging
from typing import Callable, List, Optional

import numpy as np

from ..core.audio_file import AudioFile
from ..core.project import Project
from ..core.segment import Segment
from ..settings import Settings
from ..ffmpeg_backend.audio_decoder import AudioDecoder
from ..ffmpeg_backend.exporter import Exporter
from ..analysis.audio_analyzer import AudioAnalyzer, WindowFeatures
from ..analysis.segment_detector import SegmentDetector
from ..analysis.cluster_engine import ClusterEngine
from ..processing.gain_calculator import GainCalculator
from ..processing.gain_processor import GainProcessor

logger = logging.getLogger("audiodesk.controller")


class AppController:
    """Coordina el análisis, el procesamiento y la exportación del audio."""

    def __init__(self, project: Optional[Project] = None):
        self.project = project or Project()
        self._last_features: Optional[WindowFeatures] = None

    # ------------------------------------------------------------------
    # Apertura / cierre
    # ------------------------------------------------------------------
    def open_file(self, path: str, report_progress: Optional[Callable[[str], None]] = None) -> AudioFile:
        if report_progress:
            report_progress("Abriendo archivo y detectando formato...")
        decoder = AudioDecoder(
            target_sample_rate=self.project.settings.internal_sample_rate,
            target_channels=self.project.settings.internal_channels,
        )
        audio_file = AudioFile()
        audio_file.open(path, decoder)
        self.project.audio_file = audio_file
        self.project.original_samples = audio_file.samples.copy()
        self.project.segments = []
        self.project.processed = False
        logger.info("Archivo abierto: %s (%.2f s)", path, audio_file.duration)
        return audio_file

    def close_file(self) -> None:
        self.project.audio_file.close()
        self.project.reset()

    # ------------------------------------------------------------------
    # Análisis
    # ------------------------------------------------------------------
    def analyze(self, report_progress: Optional[Callable[[str], None]] = None) -> List[Segment]:
        """Ejecuta el flujo completo de análisis: features -> segmentos -> clusters -> ganancia."""
        audio_file = self.project.audio_file
        if audio_file.samples is None:
            raise RuntimeError("No hay ningún archivo abierto para analizar.")

        self.project.snapshot("antes de analizar")

        settings = self.project.settings
        if report_progress:
            report_progress("Calculando RMS y características espectrales...")
        analyzer = AudioAnalyzer(settings)
        features = analyzer.analyze(audio_file.samples, audio_file.sample_rate)
        self._last_features = features

        if report_progress:
            report_progress("Detectando segmentos...")
        detector = SegmentDetector(settings)
        segments = detector.detect(features)

        if report_progress:
            report_progress("Agrupando interlocutores/fuentes (clustering)...")
        cluster_engine = ClusterEngine(settings)
        cluster_engine.cluster(segments)

        if report_progress:
            report_progress("Calculando ganancia por segmento...")
        gain_calc = GainCalculator(settings)
        gain_calc.calculate(segments)

        self.project.segments = segments
        self.project.processed = False
        logger.info("Análisis completo: %d segmentos detectados", len(segments))
        return segments

    def recalculate(self, report_progress: Optional[Callable[[str], None]] = None) -> List[Segment]:
        """Recalcula tras modificar parámetros. Si ya hay segmentos y solo
        cambió la estrategia/ganancia objetivo, evita repetir el análisis
        espectral completo; si cambiaron parámetros de detección, reanaliza.
        """
        return self.analyze(report_progress=report_progress)

    def recalculate_gain_only(self) -> List[Segment]:
        """Recalcula solo la ganancia (p. ej. tras cambiar la estrategia o
        el RMS objetivo), sin repetir la detección de segmentos ni el
        clustering. Mucho más rápido que ``recalculate``.
        """
        if not self.project.segments:
            return []
        self.project.snapshot("antes de recalcular ganancia")
        GainCalculator(self.project.settings).calculate(self.project.segments)
        self.project.processed = False
        return self.project.segments

    # ------------------------------------------------------------------
    # Procesado
    # ------------------------------------------------------------------
    def apply_corrections(self, report_progress: Optional[Callable[[str], None]] = None) -> np.ndarray:
        audio_file = self.project.audio_file
        if audio_file.samples is None:
            raise RuntimeError("No hay ningún archivo abierto.")
        if not self.project.segments:
            raise RuntimeError("Ejecuta primero el análisis antes de aplicar correcciones.")

        if report_progress:
            report_progress("Aplicando ganancia con fundidos suaves...")

        original = self.project.original_samples
        if original is None:
            original = audio_file.samples

        processor = GainProcessor(self.project.settings)
        processed = processor.apply(original, audio_file.sample_rate, self.project.segments)
        audio_file.replace_samples(processed)
        self.project.processed = True
        logger.info("Correcciones aplicadas sobre %d segmentos.", len(self.project.segments))
        return processed

    def cancel_processing(self) -> None:
        """Descarta el resultado procesado y vuelve al audio original decodificado."""
        if self.project.original_samples is not None:
            self.project.audio_file.replace_samples(self.project.original_samples.copy())
        self.project.processed = False

    # ------------------------------------------------------------------
    # Exportación
    # ------------------------------------------------------------------
    def export(self, path: str, report_progress: Optional[Callable[[str], None]] = None) -> str:
        audio_file = self.project.audio_file
        if audio_file.samples is None:
            raise RuntimeError("No hay muestras que exportar.")
        if report_progress:
            report_progress(f"Codificando y guardando en {path}...")
        exporter = Exporter()
        audio_file.save(path, exporter, self.project.settings)
        return path

    # ------------------------------------------------------------------
    # Reproducción (helper: devuelve las muestras crudas para que la GUI
    # las envíe al backend de audio que prefiera, p. ej. sounddevice)
    # ------------------------------------------------------------------
    def get_playback_samples(self, original: bool = False) -> tuple:
        audio_file = self.project.audio_file
        if original and self.project.original_samples is not None:
            return self.project.original_samples, audio_file.sample_rate
        return audio_file.samples, audio_file.sample_rate

    def get_segment_samples(self, segment: Segment, original: bool = False) -> tuple:
        samples, sr = self.get_playback_samples(original=original)
        start_frame = int(segment.start * sr)
        end_frame = int(segment.end * sr)
        return samples[:, start_frame:end_frame], sr

    # ------------------------------------------------------------------
    # Configuración / historial
    # ------------------------------------------------------------------
    def update_settings(self, **kwargs) -> None:
        for key, value in kwargs.items():
            if hasattr(self.project.settings, key):
                setattr(self.project.settings, key, value)
            else:
                raise AttributeError(f"Parámetro de configuración desconocido: {key}")

    def undo(self) -> bool:
        return self.project.undo()

    def redo(self) -> bool:
        return self.project.redo()
