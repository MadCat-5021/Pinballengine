"""Full-screen display for the boot splash and application modes."""

import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QColor, QKeyEvent, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QApplication, QWidget


class DisplayManager(QWidget):
    """Draw the boot splash and a temporary label for each application mode."""

    def __init__(self, splash_path: Path) -> None:
        if sys.platform.startswith("linux") and not any(
            os.environ.get(name) for name in ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM")
        ):
            raise RuntimeError("Display requires a graphical session on the Raspberry Pi")
        self._app = QApplication.instance() or QApplication([])
        if not isinstance(self._app, QApplication):
            raise RuntimeError("Display requires a QApplication")
        super().__init__()
        self._splash = QPixmap(str(splash_path))
        if self._splash.isNull():
            raise ValueError(f"Unable to load boot splash image: {splash_path}")
        self._mode = "BOOT"
        self._closed = False
        self.setWindowTitle("Pinballengine")

    def start(self) -> None:
        """Show the window and render the initial splash."""
        self.showFullScreen()
        self._app.processEvents()

    def show_mode(self, mode: str) -> None:
        """Display a placeholder for the current application mode."""
        self._mode = mode
        self.update()

    def poll(self) -> bool:
        """Process display events and return whether the window is open."""
        self._app.processEvents()
        return not self._closed

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("black"))
        if self._mode == "BOOT":
            scaled = self._splash.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(
                (self.width() - scaled.width()) // 2,
                (self.height() - scaled.height()) // 2,
                scaled,
            )
        else:
            painter.setPen(QColor("white"))
            font = painter.font()
            font.setPointSize(36)
            painter.setFont(font)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._mode)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closed = True
        super().closeEvent(event)
