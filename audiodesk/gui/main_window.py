"""Ventana principal de AudioDesk.

Importante: esta capa NUNCA importa ``av``/FFmpeg ni las clases de
análisis/procesado directamente. Toda la lógica pasa por
``AppController``, que es la única puerta de entrada al resto del
programa (ver ``controller/app_controller.py``).
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QPushButton,
    QFileDialog, QMessageBox, QLabel, QStatusBar, QProgressBar, QDialog,
    QFormLayout, QComboBox, QSpinBox, QDialogButtonBox, QToolBar
)

from ..controller.app_controller import AppController
from ..core.project import Project
from ..settings import Settings
from ..utils.threading_utils import WorkerThread

from .waveform_widget import WaveformWidget
from .params_panel import ParamsPanel
from .results_panel import ResultsPanel
from .segments_panel import SegmentsPanel
from .playback_controller import PlaybackController

logger = logging.getLogger("audiodesk.gui")

_OUTPUT_FILTERS = {
    "wav": "WAV (*.wav)",
    "mp3": "MP3 (*.mp3)",
    "ogg": "OGG Vorbis (*.ogg)",
    "flac": "FLAC (*.flac)",
}


class ExportSettingsDialog(QDialog):
    """Configuración de exportación (Menú Configuración)."""

    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configuración de exportación")
        self._settings = settings
        layout = QFormLayout(self)

        self.format_combo = QComboBox()
        self.format_combo.addItems(["wav", "mp3", "ogg", "flac"])
        self.format_combo.setCurrentText(settings.output_format)
        layout.addRow("Formato de salida:", self.format_combo)

        self.bitrate_spin = QSpinBox()
        self.bitrate_spin.setRange(64, 320)
        self.bitrate_spin.setSingleStep(32)
        self.bitrate_spin.setSuffix(" kbps")
        self.bitrate_spin.setValue(settings.output_bitrate_kbps)
        layout.addRow("Bitrate (mp3/ogg):", self.bitrate_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def apply_to_settings(self) -> None:
        self._settings.output_format = self.format_combo.currentText()
        self._settings.output_bitrate_kbps = self.bitrate_spin.value()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AudioDesk — Igualador automático de niveles (beta)")
        self.resize(1180, 760)

        self.controller = AppController(Project())
        self.playback = PlaybackController()
        self._current_worker: Optional[WorkerThread] = None
        self._showing_corrected = False

        self._build_menu()
        self._build_central_widget()
        self._build_status_bar()
        self._connect_signals()
        self._set_actions_enabled(has_file=False, has_segments=False, has_processed=False)

    # ------------------------------------------------------------------
    # Construcción de la interfaz
    # ------------------------------------------------------------------
    def _build_menu(self) -> None:
        menubar = self.menuBar()

        # Archivo
        file_menu = menubar.addMenu("&Archivo")
        self.act_open = QAction("Abrir…", self)
        self.act_open.setShortcut(QKeySequence.Open)
        self.act_open.triggered.connect(self.on_open_file)
        file_menu.addAction(self.act_open)

        self.act_export = QAction("Exportar / Guardar como…", self)
        self.act_export.setShortcut(QKeySequence.Save)
        self.act_export.triggered.connect(self.on_export)
        file_menu.addAction(self.act_export)

        file_menu.addSeparator()
        act_quit = QAction("Salir", self)
        act_quit.setShortcut(QKeySequence.Quit)
        act_quit.triggered.connect(self.close)
        file_menu.addAction(act_quit)

        # Editar
        edit_menu = menubar.addMenu("&Editar")
        self.act_undo = QAction("Deshacer", self)
        self.act_undo.setShortcut(QKeySequence.Undo)
        self.act_undo.triggered.connect(self.on_undo)
        edit_menu.addAction(self.act_undo)

        self.act_redo = QAction("Rehacer", self)
        self.act_redo.setShortcut(QKeySequence.Redo)
        self.act_redo.triggered.connect(self.on_redo)
        edit_menu.addAction(self.act_redo)

        # Análisis
        analysis_menu = menubar.addMenu("A&nálisis")
        self.act_analyze = QAction("Analizar archivo", self)
        self.act_analyze.triggered.connect(self.on_analyze)
        analysis_menu.addAction(self.act_analyze)

        self.act_recalc = QAction("Recalcular", self)
        self.act_recalc.triggered.connect(self.on_recalculate)
        analysis_menu.addAction(self.act_recalc)

        # Procesar
        process_menu = menubar.addMenu("&Procesar")
        self.act_apply = QAction("Aplicar correcciones", self)
        self.act_apply.triggered.connect(self.on_apply_corrections)
        process_menu.addAction(self.act_apply)

        self.act_cancel = QAction("Cancelar proceso", self)
        self.act_cancel.triggered.connect(self.on_cancel_processing)
        process_menu.addAction(self.act_cancel)

        # Herramientas
        tools_menu = menubar.addMenu("&Herramientas")
        act_reset_zoom = QAction("Restablecer zoom de la forma de onda", self)
        act_reset_zoom.triggered.connect(lambda: self.waveform.reset_zoom())
        tools_menu.addAction(act_reset_zoom)

        # Configuración
        config_menu = menubar.addMenu("&Configuración")
        act_export_settings = QAction("Exportación…", self)
        act_export_settings.triggered.connect(self.on_open_export_settings)
        config_menu.addAction(act_export_settings)

        # Ayuda
        help_menu = menubar.addMenu("A&yuda")
        act_about = QAction("Acerca de AudioDesk", self)
        act_about.triggered.connect(self.on_about)
        help_menu.addAction(act_about)

    def _build_central_widget(self) -> None:
        central = QWidget()
        outer_layout = QVBoxLayout(central)

        # Forma de onda + controles de reproducción
        self.waveform = WaveformWidget()
        outer_layout.addWidget(self.waveform, stretch=3)

        transport_row = QHBoxLayout()
        self.btn_play_original = QPushButton("▶ Reproducir original")
        self.btn_play_corrected = QPushButton("▶ Reproducir corregido")
        self.btn_stop = QPushButton("■ Detener")
        transport_row.addWidget(self.btn_play_original)
        transport_row.addWidget(self.btn_play_corrected)
        transport_row.addWidget(self.btn_stop)
        transport_row.addStretch(1)

        self.btn_analyze = QPushButton("Analizar")
        self.btn_recalc = QPushButton("Recalcular")
        self.btn_apply = QPushButton("Aplicar correcciones")
        self.btn_cancel = QPushButton("Cancelar")
        self.btn_export = QPushButton("Guardar")
        for b in (self.btn_analyze, self.btn_recalc, self.btn_apply, self.btn_cancel, self.btn_export):
            transport_row.addWidget(b)
        outer_layout.addLayout(transport_row)

        # Paneles inferiores
        self.params_panel = ParamsPanel()
        self.results_panel = ResultsPanel()
        self.segments_panel = SegmentsPanel()

        bottom_splitter = QSplitter(Qt.Horizontal)
        bottom_splitter.addWidget(self.params_panel)
        bottom_splitter.addWidget(self.results_panel)
        bottom_splitter.addWidget(self.segments_panel)
        bottom_splitter.setSizes([300, 350, 350])

        outer_layout.addWidget(bottom_splitter, stretch=2)

        self.setCentralWidget(central)

    def _build_status_bar(self) -> None:
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_label = QLabel("Listo.")
        self.status_bar.addWidget(self.status_label, stretch=1)
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(200)
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setVisible(False)
        self.status_bar.addPermanentWidget(self.progress_bar)

    def _connect_signals(self) -> None:
        self.btn_analyze.clicked.connect(self.on_analyze)
        self.btn_recalc.clicked.connect(self.on_recalculate)
        self.btn_apply.clicked.connect(self.on_apply_corrections)
        self.btn_cancel.clicked.connect(self.on_cancel_processing)
        self.btn_export.clicked.connect(self.on_export)

        self.params_panel.analyze_requested.connect(self.on_analyze)
        self.params_panel.recalculate_requested.connect(self.on_recalculate)

        self.btn_play_original.clicked.connect(lambda: self.on_play(original=True))
        self.btn_play_corrected.clicked.connect(lambda: self.on_play(original=False))
        self.btn_stop.clicked.connect(self.on_stop)

        self.segments_panel.segment_selected.connect(self.on_segment_selected)

    # ------------------------------------------------------------------
    # Utilidades de estado
    # ------------------------------------------------------------------
    def _set_actions_enabled(self, has_file: bool, has_segments: bool, has_processed: bool) -> None:
        for w in (self.act_export, self.btn_export, self.act_analyze, self.btn_analyze,
                  self.btn_play_original, self.act_apply):
            w.setEnabled(has_file)
        for w in (self.act_recalc, self.btn_recalc, self.act_apply, self.btn_apply):
            w.setEnabled(has_file and has_segments)
        for w in (self.act_cancel, self.btn_cancel, self.btn_play_corrected):
            w.setEnabled(has_file and has_processed)
        self.act_undo.setEnabled(self.controller.project.can_undo)
        self.act_redo.setEnabled(self.controller.project.can_redo)

    def _run_async(self, fn, on_success, *args, **kwargs) -> None:
        self.progress_bar.setVisible(True)
        self._set_busy(True)
        worker = WorkerThread(fn, *args, **kwargs)
        worker.progress.connect(self._on_progress_message)
        worker.finished_ok.connect(lambda result: self._on_worker_finished(result, on_success))
        worker.failed.connect(self._on_worker_failed)
        self._current_worker = worker  # evita que el GC lo destruya en marcha
        worker.start()

    def _set_busy(self, busy: bool) -> None:
        self.setEnabled(not busy)
        # la barra de estado debe seguir visible aunque la ventana esté "ocupada"
        self.status_bar.setEnabled(True)

    def _on_progress_message(self, message: str) -> None:
        self.status_label.setText(message)

    def _on_worker_finished(self, result, on_success) -> None:
        self.progress_bar.setVisible(False)
        self._set_busy(False)
        self.status_label.setText("Listo.")
        on_success(result)

    def _on_worker_failed(self, message: str) -> None:
        self.progress_bar.setVisible(False)
        self._set_busy(False)
        self.status_label.setText("Se produjo un error.")
        logger.error(message)
        QMessageBox.critical(self, "Error", message.split("\n")[0])

    # ------------------------------------------------------------------
    # Acciones: Archivo
    # ------------------------------------------------------------------
    def on_open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Abrir archivo de audio", "",
            "Audio (*.wav *.mp3 *.ogg *.flac *.m4a *.aac *.wma *.opus);;Todos los archivos (*)"
        )
        if not path:
            return
        self._run_async(self.controller.open_file, self._on_file_opened, path)

    def _on_file_opened(self, audio_file) -> None:
        self.waveform.set_audio(audio_file.samples, audio_file.sample_rate)
        self.waveform.set_segments([])
        self.results_panel.clear()
        self.segments_panel.clear()
        self._showing_corrected = False
        self._set_actions_enabled(has_file=True, has_segments=False, has_processed=False)
        self.status_label.setText(
            f"Archivo abierto: {os.path.basename(audio_file.path)} "
            f"({audio_file.duration:.1f}s, {audio_file.sample_rate} Hz)"
        )

    def on_export(self) -> None:
        settings = self.controller.project.settings
        default_filter = _OUTPUT_FILTERS.get(settings.output_format, "WAV (*.wav)")
        filters = ";;".join(_OUTPUT_FILTERS.values())
        path, _ = QFileDialog.getSaveFileName(self, "Exportar resultado", "", filters, default_filter)
        if not path:
            return
        self._run_async(self.controller.export, self._on_exported, path)

    def _on_exported(self, path: str) -> None:
        self.status_label.setText(f"Archivo guardado en {path}")
        QMessageBox.information(self, "Exportación completada", f"Archivo guardado en:\n{path}")

    # ------------------------------------------------------------------
    # Acciones: Editar
    # ------------------------------------------------------------------
    def on_undo(self) -> None:
        if self.controller.undo():
            self._refresh_after_history_change()

    def on_redo(self) -> None:
        if self.controller.redo():
            self._refresh_after_history_change()

    def _refresh_after_history_change(self) -> None:
        segments = self.controller.project.segments
        self.waveform.set_segments(segments)
        self.segments_panel.set_segments(segments)
        summary = self.controller.project.speakers_summary()
        self.results_panel.set_summary(
            summary, self.controller.project.audio_file.duration,
            self.controller.project.audio_file.samples.mean() if segments else 0.0,
        )
        self.params_panel.load_values(self.controller.project.settings)
        self._set_actions_enabled(has_file=True, has_segments=bool(segments),
                                   has_processed=self.controller.project.processed)

    # ------------------------------------------------------------------
    # Acciones: Análisis
    # ------------------------------------------------------------------
    def on_analyze(self) -> None:
        self.controller.update_settings(**self.params_panel.get_values())
        self._run_async(self.controller.analyze, self._on_analyzed)

    def on_recalculate(self) -> None:
        self.controller.update_settings(**self.params_panel.get_values())
        self._run_async(self.controller.recalculate, self._on_analyzed)

    def _on_analyzed(self, segments) -> None:
        self.waveform.set_segments(segments)
        self.segments_panel.set_segments(segments)
        project = self.controller.project
        summary = project.speakers_summary()
        self.results_panel.set_summary(summary, project.audio_file.duration, self._global_rms_db())
        self._set_actions_enabled(has_file=True, has_segments=bool(segments), has_processed=False)
        self._showing_corrected = False
        self.status_label.setText(f"Análisis completado: {len(segments)} segmentos detectados.")

    def _global_rms_db(self) -> float:
        import numpy as np
        samples = self.controller.project.audio_file.samples
        if samples is None or samples.size == 0:
            return -100.0
        rms = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)) + 1e-10)
        return 20.0 * np.log10(rms)

    # ------------------------------------------------------------------
    # Acciones: Procesar
    # ------------------------------------------------------------------
    def on_apply_corrections(self) -> None:
        self._run_async(self.controller.apply_corrections, self._on_applied)

    def _on_applied(self, processed_samples) -> None:
        self._showing_corrected = True
        self.waveform.set_audio(processed_samples, self.controller.project.audio_file.sample_rate)
        self.waveform.set_segments(self.controller.project.segments)
        self._set_actions_enabled(has_file=True, has_segments=True, has_processed=True)
        self.status_label.setText("Correcciones aplicadas. Puedes comparar, guardar o cancelar.")

    def on_cancel_processing(self) -> None:
        self.controller.cancel_processing()
        audio_file = self.controller.project.audio_file
        self.waveform.set_audio(audio_file.samples, audio_file.sample_rate)
        self.waveform.set_segments(self.controller.project.segments)
        self._showing_corrected = False
        self._set_actions_enabled(has_file=True, has_segments=bool(self.controller.project.segments),
                                   has_processed=False)
        self.status_label.setText("Proceso cancelado. Se ha restaurado el audio original.")

    # ------------------------------------------------------------------
    # Reproducción
    # ------------------------------------------------------------------
    def on_play(self, original: bool) -> None:
        if not self.playback.available:
            QMessageBox.warning(
                self, "Reproducción no disponible",
                "El paquete 'sounddevice' no está instalado o no hay dispositivo de audio disponible."
            )
            return
        samples, sr = self.controller.get_playback_samples(original=original)
        if samples is None:
            return
        self.playback.play(samples, sr)

    def on_stop(self) -> None:
        self.playback.stop()

    def on_segment_selected(self, index: int) -> None:
        segments = self.controller.project.segments
        if not (0 <= index < len(segments)):
            return
        seg = segments[index]
        self.waveform.highlight_segment(index)
        self.waveform.seek_to_segment(seg.start, seg.end)
        if self.playback.available:
            samples, sr = self.controller.get_segment_samples(seg, original=not self._showing_corrected)
            self.playback.play(samples, sr)

    # ------------------------------------------------------------------
    # Configuración / Ayuda
    # ------------------------------------------------------------------
    def on_open_export_settings(self) -> None:
        dialog = ExportSettingsDialog(self.controller.project.settings, self)
        if dialog.exec() == QDialog.Accepted:
            dialog.apply_to_settings()

    def on_about(self) -> None:
        QMessageBox.information(
            self, "Acerca de AudioDesk",
            "AudioDesk (beta)\n\n"
            "Igualador automático de niveles de audio entre interlocutores.\n"
            "Motor basado en FFmpeg (libavformat/libavcodec/libswresample) vía PyAV.\n"
        )
