"""Widget de forma de onda: zoom, desplazamiento, selección de regiones y
resaltado de segmentos detectados.
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QLinearGradient
from PySide6.QtWidgets import QWidget

_SPEAKER_COLORS = [
    QColor(90, 170, 255, 90),
    QColor(255, 140, 90, 90),
    QColor(140, 230, 140, 90),
    QColor(230, 140, 230, 90),
    QColor(230, 220, 90, 90),
]


class WaveformWidget(QWidget):
    """Muestra la envolvente (min/max) de la señal y permite interactuar."""

    selection_changed = Signal(float, float)   # start_s, end_s
    seek_requested = Signal(float)             # posición en segundos

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(160)
        self.setMouseTracking(True)

        self._mono: Optional[np.ndarray] = None
        self._sample_rate: int = 44100
        self._duration: float = 0.0

        self._view_start: float = 0.0
        self._view_end: float = 0.0

        self._segments: List = []
        self._highlighted_index: Optional[int] = None
        self._selection: Optional[tuple] = None
        self._playhead: Optional[float] = None

        self._env_min: Optional[np.ndarray] = None
        self._env_max: Optional[np.ndarray] = None

        self._dragging = False
        self._drag_start_x = 0

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------
    def set_audio(self, samples: Optional[np.ndarray], sample_rate: int) -> None:
        if samples is None or samples.size == 0:
            self._mono = None
            self._duration = 0.0
        else:
            self._mono = samples.mean(axis=0) if samples.ndim > 1 else samples
            self._sample_rate = sample_rate
            self._duration = self._mono.shape[0] / float(sample_rate)
        self._view_start = 0.0
        self._view_end = self._duration
        self._selection = None
        self._playhead = None
        self._rebuild_envelope()
        self.update()

    def set_segments(self, segments: List) -> None:
        self._segments = segments
        self.update()

    def highlight_segment(self, index: Optional[int]) -> None:
        self._highlighted_index = index
        self.update()

    def seek_to_segment(self, start_s: float, end_s: float, padding_ratio: float = 0.15) -> None:
        """Ajusta la vista para que el segmento sea claramente visible."""
        if self._duration <= 0:
            return
        dur = max(end_s - start_s, 0.01)
        pad = dur * padding_ratio
        new_start = max(0.0, start_s - pad)
        new_end = min(self._duration, end_s + pad)
        min_view = dur * (1 + 2 * padding_ratio)
        if new_end - new_start < min_view:
            center = (new_start + new_end) / 2
            new_start = max(0.0, center - min_view / 2)
            new_end = min(self._duration, new_start + min_view)
        self._view_start, self._view_end = new_start, new_end
        self._rebuild_envelope()
        self.update()

    def reset_zoom(self) -> None:
        self._view_start, self._view_end = 0.0, self._duration
        self._rebuild_envelope()
        self.update()

    def set_playhead(self, position_s: Optional[float]) -> None:
        self._playhead = position_s
        self.update()

    @property
    def selection(self) -> Optional[tuple]:
        return self._selection

    # ------------------------------------------------------------------
    # Envolvente (cálculo de min/max por columna de píxel)
    # ------------------------------------------------------------------
    def _rebuild_envelope(self) -> None:
        w = max(1, self.width())
        if self._mono is None or self._duration <= 0:
            self._env_min = self._env_max = None
            return
        start_frame = int(self._view_start * self._sample_rate)
        end_frame = int(self._view_end * self._sample_rate)
        end_frame = min(end_frame, self._mono.shape[0])
        start_frame = max(0, min(start_frame, end_frame))
        n = end_frame - start_frame
        if n <= 0:
            self._env_min = self._env_max = None
            return
        # Reformar a (w, samples_per_pixel) recortando el sobrante.
        per_pixel = max(1, n // w)
        usable = per_pixel * w
        chunk = self._mono[start_frame:start_frame + usable]
        if usable == 0:
            self._env_min = self._env_max = None
            return
        reshaped = chunk[:usable].reshape(w, per_pixel) if usable == per_pixel * w else None
        if reshaped is None:
            # último tramo más corto: procesar por separado
            self._env_min = np.zeros(w)
            self._env_max = np.zeros(w)
            for x in range(w):
                s0 = start_frame + x * (n // w)
                s1 = min(s0 + max(1, n // w), end_frame)
                seg = self._mono[s0:s1]
                if seg.size:
                    self._env_min[x] = seg.min()
                    self._env_max[x] = seg.max()
        else:
            self._env_min = reshaped.min(axis=1)
            self._env_max = reshaped.max(axis=1)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        self._rebuild_envelope()
        super().resizeEvent(event)

    # ------------------------------------------------------------------
    # Dibujo
    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 (Qt override)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, False)
        w, h = self.width(), self.height()
        mid = h / 2

        gradient = QLinearGradient(0, 0, 0, h)
        gradient.setColorAt(0, QColor(30, 32, 38))
        gradient.setColorAt(1, QColor(18, 19, 23))
        painter.fillRect(self.rect(), gradient)

        if self._mono is None or self._env_min is None:
            painter.setPen(QColor(150, 150, 155))
            painter.drawText(self.rect(), Qt.AlignCenter, "Abre un archivo de audio para ver la forma de onda")
            painter.end()
            return

        # Segmentos (dibujados antes que la onda, como fondo coloreado)
        for i, seg in enumerate(self._segments):
            x0 = self._time_to_x(seg.start)
            x1 = self._time_to_x(seg.end)
            if x1 < 0 or x0 > w:
                continue
            color = _SPEAKER_COLORS[seg.speaker_id % len(_SPEAKER_COLORS)] if seg.speaker_id >= 0 \
                else QColor(120, 120, 120, 60)
            painter.fillRect(int(x0), 0, max(1, int(x1 - x0)), h, color)
            if i == self._highlighted_index:
                pen = QPen(QColor(255, 255, 255), 2)
                painter.setPen(pen)
                painter.drawRect(int(x0), 1, max(1, int(x1 - x0)), h - 2)

        # Forma de onda
        pen = QPen(QColor(120, 200, 255))
        painter.setPen(pen)
        scale = (h / 2) * 0.92
        for x in range(min(w, len(self._env_min))):
            y0 = mid - self._env_max[x] * scale
            y1 = mid - self._env_min[x] * scale
            painter.drawLine(x, int(y0), x, int(y1))

        # Línea central
        painter.setPen(QColor(70, 72, 80))
        painter.drawLine(0, int(mid), w, int(mid))

        # Selección
        if self._selection:
            x0 = self._time_to_x(self._selection[0])
            x1 = self._time_to_x(self._selection[1])
            painter.fillRect(int(min(x0, x1)), 0, max(1, int(abs(x1 - x0))), h, QColor(255, 255, 255, 40))

        # Playhead
        if self._playhead is not None:
            x = self._time_to_x(self._playhead)
            if 0 <= x <= w:
                painter.setPen(QPen(QColor(255, 80, 80), 2))
                painter.drawLine(int(x), 0, int(x), h)

        painter.end()

    # ------------------------------------------------------------------
    # Conversión tiempo <-> píxel
    # ------------------------------------------------------------------
    def _time_to_x(self, t: float) -> float:
        span = max(self._view_end - self._view_start, 1e-6)
        return (t - self._view_start) / span * self.width()

    def _x_to_time(self, x: float) -> float:
        span = self._view_end - self._view_start
        return self._view_start + (x / max(1, self.width())) * span

    # ------------------------------------------------------------------
    # Interacción de ratón
    # ------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._mono is None:
            return
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._drag_start_x = event.position().x()
            t = self._x_to_time(self._drag_start_x)
            self._selection = (t, t)
            self.seek_requested.emit(t)
            self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging and self._mono is not None:
            t0 = self._x_to_time(self._drag_start_x)
            t1 = self._x_to_time(event.position().x())
            self._selection = (min(t0, t1), max(t0, t1))
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._dragging:
            self._dragging = False
            if self._selection and abs(self._selection[1] - self._selection[0]) > 0.01:
                self.selection_changed.emit(*self._selection)
            self.update()

    def wheelEvent(self, event) -> None:  # noqa: N802
        if self._mono is None:
            return
        factor = 0.8 if event.angleDelta().y() > 0 else 1.25
        cursor_t = self._x_to_time(event.position().x())
        span = (self._view_end - self._view_start) * factor
        span = max(0.05, min(self._duration, span))
        new_start = cursor_t - (cursor_t - self._view_start) * factor
        new_start = max(0.0, min(new_start, self._duration - span))
        self._view_start = new_start
        self._view_end = new_start + span
        self._rebuild_envelope()
        self.update()
