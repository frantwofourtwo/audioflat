"""Panel de parámetros: umbral de volumen, duración mínima de segmentos,
suavizado, ganancia máxima y RMS objetivo.
"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QWidget, QFormLayout, QDoubleSpinBox, QSpinBox, QComboBox, QCheckBox,
    QGroupBox, QVBoxLayout, QLabel, QPushButton, QHBoxLayout
)

_STRATEGY_LABELS = {
    "equalize": "Igualar ambos niveles",
    "raise_low": "Aumentar solo el más bajo",
    "lower_high": "Reducir solo el más alto",
    "manual_target": "Nivel RMS manual",
}
_STRATEGY_KEYS = list(_STRATEGY_LABELS.keys())


class ParamsPanel(QWidget):
    """Panel lateral de configuración de análisis y corrección."""

    analyze_requested = Signal()
    recalculate_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        # --- Detección ---
        detect_box = QGroupBox("Detección de segmentos")
        detect_form = QFormLayout(detect_box)

        self.rms_threshold = QDoubleSpinBox()
        self.rms_threshold.setRange(-90.0, 0.0)
        self.rms_threshold.setSuffix(" dB")
        self.rms_threshold.setValue(-40.0)
        detect_form.addRow("Umbral mínimo de volumen:", self.rms_threshold)

        self.min_duration = QDoubleSpinBox()
        self.min_duration.setRange(0.05, 10.0)
        self.min_duration.setSingleStep(0.05)
        self.min_duration.setSuffix(" s")
        self.min_duration.setValue(0.35)
        detect_form.addRow("Duración mínima del segmento:", self.min_duration)

        self.merge_gap = QDoubleSpinBox()
        self.merge_gap.setRange(0.0, 5.0)
        self.merge_gap.setSingleStep(0.05)
        self.merge_gap.setSuffix(" s")
        self.merge_gap.setValue(0.25)
        detect_form.addRow("Fusionar huecos menores que:", self.merge_gap)

        layout.addWidget(detect_box)

        # --- Clustering ---
        cluster_box = QGroupBox("Interlocutores / fuentes")
        cluster_form = QFormLayout(cluster_box)

        self.n_speakers = QSpinBox()
        self.n_speakers.setRange(1, 6)
        self.n_speakers.setValue(2)
        cluster_form.addRow("Número de interlocutores:", self.n_speakers)

        self.use_mfcc = QCheckBox("Usar MFCC (más robusto, más lento)")
        cluster_form.addRow(self.use_mfcc)

        layout.addWidget(cluster_box)

        # --- Corrección de ganancia ---
        gain_box = QGroupBox("Corrección de volumen")
        gain_form = QFormLayout(gain_box)

        self.strategy = QComboBox()
        for key in _STRATEGY_KEYS:
            self.strategy.addItem(_STRATEGY_LABELS[key], userData=key)
        gain_form.addRow("Estrategia:", self.strategy)

        self.target_rms = QDoubleSpinBox()
        self.target_rms.setRange(-60.0, 0.0)
        self.target_rms.setSuffix(" dB")
        self.target_rms.setValue(-20.0)
        gain_form.addRow("Nivel RMS objetivo:", self.target_rms)

        self.max_gain = QDoubleSpinBox()
        self.max_gain.setRange(0.0, 40.0)
        self.max_gain.setSuffix(" dB")
        self.max_gain.setValue(18.0)
        gain_form.addRow("Ganancia máxima permitida:", self.max_gain)

        self.fade_ms = QDoubleSpinBox()
        self.fade_ms.setRange(1.0, 500.0)
        self.fade_ms.setSuffix(" ms")
        self.fade_ms.setValue(25.0)
        gain_form.addRow("Suavizado entre segmentos:", self.fade_ms)

        layout.addWidget(gain_box)

        # --- Botones ---
        btn_row = QHBoxLayout()
        self.analyze_btn = QPushButton("Analizar")
        self.recalc_btn = QPushButton("Recalcular")
        btn_row.addWidget(self.analyze_btn)
        btn_row.addWidget(self.recalc_btn)
        layout.addLayout(btn_row)
        layout.addStretch(1)

        self.analyze_btn.clicked.connect(self.analyze_requested.emit)
        self.recalc_btn.clicked.connect(self.recalculate_requested.emit)

    def get_values(self) -> dict:
        return {
            "rms_threshold_db": self.rms_threshold.value(),
            "min_segment_duration_s": self.min_duration.value(),
            "merge_gap_s": self.merge_gap.value(),
            "n_speakers": self.n_speakers.value(),
            "use_mfcc": self.use_mfcc.isChecked(),
            "strategy": self.strategy.currentData(),
            "target_rms_db": self.target_rms.value(),
            "max_gain_db": self.max_gain.value(),
            "min_gain_db": -self.max_gain.value(),
            "fade_ms": self.fade_ms.value(),
        }

    def load_values(self, settings) -> None:
        self.rms_threshold.setValue(settings.rms_threshold_db)
        self.min_duration.setValue(settings.min_segment_duration_s)
        self.merge_gap.setValue(settings.merge_gap_s)
        self.n_speakers.setValue(settings.n_speakers)
        self.use_mfcc.setChecked(settings.use_mfcc)
        idx = _STRATEGY_KEYS.index(settings.strategy) if settings.strategy in _STRATEGY_KEYS else 0
        self.strategy.setCurrentIndex(idx)
        self.target_rms.setValue(settings.target_rms_db)
        self.max_gain.setValue(settings.max_gain_db)
        self.fade_ms.setValue(settings.fade_ms)
