"""Estado completo de una sesión de trabajo."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import List, Optional

from .audio_file import AudioFile
from .segment import Segment
from ..settings import Settings


@dataclass
class _HistoryEntry:
    label: str
    segments: List[Segment]
    settings: Settings


@dataclass
class Project:
    """Almacena archivo cargado, configuración, segmentos e historial.

    Implementa un historial simple de deshacer/rehacer basado en copias
    profundas del estado relevante (segmentos + configuración). Para audio
    de tamaño moderado esto es más que suficiente para una beta funcional.
    """

    audio_file: AudioFile = field(default_factory=AudioFile)
    settings: Settings = field(default_factory=Settings)
    segments: List[Segment] = field(default_factory=list)
    original_samples: Optional[object] = None  # copia intacta antes de aplicar ganancia
    processed: bool = False

    _undo_stack: List[_HistoryEntry] = field(default_factory=list, repr=False)
    _redo_stack: List[_HistoryEntry] = field(default_factory=list, repr=False)

    # ------------------------------------------------------------------
    # Historial (undo/redo)
    # ------------------------------------------------------------------
    def snapshot(self, label: str) -> None:
        """Guarda el estado actual en la pila de deshacer."""
        entry = _HistoryEntry(
            label=label,
            segments=copy.deepcopy(self.segments),
            settings=copy.deepcopy(self.settings),
        )
        self._undo_stack.append(entry)
        self._redo_stack.clear()

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        current = _HistoryEntry("(actual)", copy.deepcopy(self.segments), copy.deepcopy(self.settings))
        self._redo_stack.append(current)
        entry = self._undo_stack.pop()
        self.segments = entry.segments
        self.settings = entry.settings
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        current = _HistoryEntry("(actual)", copy.deepcopy(self.segments), copy.deepcopy(self.settings))
        self._undo_stack.append(current)
        entry = self._redo_stack.pop()
        self.segments = entry.segments
        self.settings = entry.settings
        return True

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    # ------------------------------------------------------------------
    def reset(self) -> None:
        self.audio_file = AudioFile()
        self.settings = Settings()
        self.segments = []
        self.original_samples = None
        self.processed = False
        self._undo_stack.clear()
        self._redo_stack.clear()

    def speakers_summary(self) -> dict:
        """Estadísticas agregadas por interlocutor (usadas por el panel de resultados)."""
        summary: dict = {}
        for seg in self.segments:
            s = summary.setdefault(seg.speaker_id, {"total_time": 0.0, "rms_values": []})
            s["total_time"] += seg.duration
            s["rms_values"].append(seg.rms_db)
        result = {}
        for speaker_id, data in summary.items():
            rms_values = data["rms_values"]
            avg_rms = sum(rms_values) / len(rms_values) if rms_values else -100.0
            result[speaker_id] = {
                "total_time": data["total_time"],
                "avg_rms_db": avg_rms,
                "n_segments": len(rms_values),
            }
        return result
