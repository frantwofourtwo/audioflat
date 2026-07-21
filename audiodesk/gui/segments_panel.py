"""Lista de todos los segmentos detectados. Al seleccionar uno, la señal
``segment_selected`` permite que la ventana principal desplace la forma de
onda, lo resalte y reproduzca únicamente ese fragmento.
"""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QGroupBox, QTableWidget, QTableWidgetItem, QHeaderView
)

_SPEAKER_NAMES = ["A", "B", "C", "D", "E"]


class SegmentsPanel(QWidget):
    segment_selected = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        box = QGroupBox("Segmentos detectados")
        box_layout = QVBoxLayout(box)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Inicio", "Fin", "RMS medio", "Interlocutor"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        box_layout.addWidget(self.table)

        layout.addWidget(box)
        self._segments: List = []

    def set_segments(self, segments: List) -> None:
        self._segments = segments
        self.table.setRowCount(len(segments))
        for row, seg in enumerate(segments):
            speaker = _SPEAKER_NAMES[seg.speaker_id % len(_SPEAKER_NAMES)] if seg.speaker_id >= 0 else "?"
            self.table.setItem(row, 0, QTableWidgetItem(f"{seg.start:.2f}s"))
            self.table.setItem(row, 1, QTableWidgetItem(f"{seg.end:.2f}s"))
            self.table.setItem(row, 2, QTableWidgetItem(f"{seg.rms_db:.1f} dB"))
            self.table.setItem(row, 3, QTableWidgetItem(speaker))

    def clear(self) -> None:
        self._segments = []
        self.table.setRowCount(0)

    def _on_selection_changed(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self.segment_selected.emit(rows[0].row())

    def select_row(self, index: int) -> None:
        self.table.blockSignals(True)
        self.table.selectRow(index)
        self.table.blockSignals(False)
