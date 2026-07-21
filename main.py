#!/usr/bin/env python3
"""Punto de entrada de AudioDesk (beta)."""
import sys
import logging

from PySide6.QtWidgets import QApplication

from audiodesk.utils.logging_utils import setup_logging
from audiodesk.gui.main_window import MainWindow


def main() -> int:
    setup_logging(level=logging.INFO)
    app = QApplication(sys.argv)
    app.setApplicationName("AudioDesk")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
