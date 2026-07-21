"""Pruebas automáticas del núcleo de análisis y corrección de ganancia.

Ejecutar con:  python -m pytest tests/ -v
(o simplemente: python -m unittest discover tests)
"""
import unittest

import numpy as np

from audiodesk.settings import Settings
from audiodesk.analysis.audio_analyzer import AudioAnalyzer
from audiodesk.analysis.segment_detector import SegmentDetector
from audiodesk.analysis.cluster_engine import ClusterEngine
from audiodesk.processing.gain_calculator import GainCalculator
from audiodesk.processing.gain_processor import GainProcessor
from audiodesk.core.segment import Segment


def _make_two_speaker_signal(sr=44100, duration=10.0):
    t = np.linspace(0, duration, int(sr * duration), endpoint=False)
    sig = np.zeros_like(t)

    def add_voice(t0, t1, freq, amp):
        mask = (t >= t0) & (t < t1)
        sig[mask] += amp * np.sin(2 * np.pi * freq * t[mask])

    add_voice(0.5, 3.5, 180, 0.5)   # hablante fuerte
    add_voice(4.5, 7.0, 220, 0.06)  # hablante flojo
    sig += np.random.normal(0, 0.001, size=sig.shape)
    return np.stack([sig, sig], axis=0).astype(np.float32), sr


class TestAnalysisPipeline(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(n_speakers=2, target_rms_db=-20.0, strategy="equalize")
        self.samples, self.sr = _make_two_speaker_signal()

    def test_analyzer_produces_windows(self):
        analyzer = AudioAnalyzer(self.settings)
        features = analyzer.analyze(self.samples, self.sr)
        self.assertGreater(features.n_windows, 0)
        self.assertEqual(len(features.rms_db), features.n_windows)

    def test_detector_finds_two_segments(self):
        analyzer = AudioAnalyzer(self.settings)
        features = analyzer.analyze(self.samples, self.sr)
        detector = SegmentDetector(self.settings)
        segments = detector.detect(features)
        self.assertEqual(len(segments), 2)
        self.assertAlmostEqual(segments[0].start, 0.5, delta=0.2)
        self.assertAlmostEqual(segments[1].start, 4.5, delta=0.2)

    def test_cluster_separates_speakers(self):
        analyzer = AudioAnalyzer(self.settings)
        features = analyzer.analyze(self.samples, self.sr)
        segments = SegmentDetector(self.settings).detect(features)
        ClusterEngine(self.settings).cluster(segments)
        speakers = {s.speaker_id for s in segments}
        self.assertEqual(len(speakers), 2)
        # El primer segmento (más fuerte) debe quedar como speaker 0.
        self.assertEqual(segments[0].speaker_id, 0)
        self.assertEqual(segments[1].speaker_id, 1)

    def test_gain_calculator_equalize(self):
        segments = [
            Segment(start=0, end=1, rms_db=-10.0, speaker_id=0),
            Segment(start=2, end=3, rms_db=-30.0, speaker_id=1),
        ]
        GainCalculator(self.settings).calculate(segments)
        self.assertAlmostEqual(segments[0].gain_db, -10.0, delta=0.01)
        self.assertAlmostEqual(segments[1].gain_db, 10.0, delta=0.01)

    def test_gain_calculator_raise_low_only(self):
        settings = Settings(strategy="raise_low", target_rms_db=-20.0)
        segments = [
            Segment(start=0, end=1, rms_db=-10.0, speaker_id=0),
            Segment(start=2, end=3, rms_db=-30.0, speaker_id=1),
        ]
        GainCalculator(settings).calculate(segments)
        self.assertEqual(segments[0].gain_db, 0.0)
        self.assertAlmostEqual(segments[1].gain_db, 10.0, delta=0.01)

    def test_gain_calculator_clamps_to_max(self):
        settings = Settings(strategy="equalize", target_rms_db=-10.0, max_gain_db=5.0, min_gain_db=-5.0)
        segments = [Segment(start=0, end=1, rms_db=-40.0, speaker_id=0)]
        GainCalculator(settings).calculate(segments)
        self.assertEqual(segments[0].gain_db, 5.0)

    def test_gain_processor_levels_signal(self):
        analyzer = AudioAnalyzer(self.settings)
        features = analyzer.analyze(self.samples, self.sr)
        segments = SegmentDetector(self.settings).detect(features)
        ClusterEngine(self.settings).cluster(segments)
        GainCalculator(self.settings).calculate(segments)
        processed = GainProcessor(self.settings).apply(self.samples, self.sr, segments)

        def rms_db(x):
            return 20 * np.log10(np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-10)

        rms_before = [rms_db(self.samples[:, int(s.start * self.sr):int(s.end * self.sr)]) for s in segments]
        rms_after = [rms_db(processed[:, int(s.start * self.sr):int(s.end * self.sr)]) for s in segments]

        # Antes de corregir, la diferencia entre hablantes es grande.
        self.assertGreater(abs(rms_before[0] - rms_before[1]), 10.0)
        # Después de corregir, deben quedar mucho más próximos entre sí.
        self.assertLess(abs(rms_after[0] - rms_after[1]), 3.0)

    def test_gain_processor_output_shape_matches_input(self):
        segments = [Segment(start=1.0, end=2.0, rms_db=-20.0, speaker_id=0, gain_db=6.0)]
        processed = GainProcessor(self.settings).apply(self.samples, self.sr, segments)
        self.assertEqual(processed.shape, self.samples.shape)

    def test_empty_segments_do_not_crash(self):
        detector_settings = Settings(rms_threshold_db=10.0)  # umbral imposible -> sin segmentos
        analyzer = AudioAnalyzer(detector_settings)
        features = analyzer.analyze(self.samples, self.sr)
        segments = SegmentDetector(detector_settings).detect(features)
        self.assertEqual(segments, [])
        ClusterEngine(detector_settings).cluster(segments)  # no debe lanzar excepción
        GainCalculator(detector_settings).calculate(segments)
        processed = GainProcessor(detector_settings).apply(self.samples, self.sr, segments)
        np.testing.assert_array_equal(processed, self.samples.astype(np.float32))


if __name__ == "__main__":
    unittest.main()
