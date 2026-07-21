"""Panel de resultados del análisis: número de interlocutores, RMS medio,
tiempo total hablado por cada uno y otras estadísticas relevantes.
"""
from __future__ import annotations

from PySide6.QtWidgets import QWidget, QVBoxLayout, QGroupBox, QTableWidget, QTableWidgetItem, QLabel, QHeaderView

_SPEAKER_NAMES = ["Interlocutor A", "Interlocutor B", "Interlocutor C", "Interlocutor D", "Interlocutor E"]


class ResultsPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        box = QGroupBox("Resultados del análisis")
        box_layout = QVBoxLayout(box)

        self.summary_label = QLabel("Analiza un archivo para ver los resultados aquí.")
        self.summary_label.setWordWrap(True)
        box_layout.addWidget(self.summary_label)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Interlocutor", "Tiempo total", "RMS medio", "Nº segmentos"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        box_layout.addWidget(self.table)

        layout.addWidget(box)

    def clear(self) -> None:
        self.table.setRowCount(0)
        self.summary_label.setText("Analiza un archivo para ver los resultados aquí.")

    def set_summary(self, summary: dict, duration: float, global_rms_db: float) -> None:
        self.table.setRowCount(len(summary))
        for row, (speaker_id, data) in enumerate(sorted(summary.items())):
            name = _SPEAKER_NAMES[speaker_id % len(_SPEAKER_NAMES)] if speaker_id >= 0 else "Sin clasificar"
            self.table.setItem(row, 0, QTableWidgetItem(name))
            self.table.setItem(row, 1, QTableWidgetItem(f"{data['total_time']:.2f} s"))
            self.table.setItem(row, 2, QTableWidgetItem(f"{data['avg_rms_db']:.1f} dB"))
            self.table.setItem(row, 3, QTableWidgetItem(str(data["n_segments"])))

        self.summary_label.setText(
            f"Duración total: {duration:.2f} s   |   "
            f"RMS global: {global_rms_db:.1f} dB   |   "
            f"Interlocutores detectados: {len(summary)}"
        )
