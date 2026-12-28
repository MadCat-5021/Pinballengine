"""Tests for the optional Qt display."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

from pinballengine.app import PinballApplication
from pinballengine.core.modes import AppMode
from pinballengine.presentation.display_manager import DisplayManager


def test_display_renders_splash_mode_and_closes(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    splash_path = tmp_path / "splash.png"
    image = QImage(10, 10, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    assert image.save(str(splash_path))

    display = DisplayManager(splash_path)
    display.start()
    assert display.poll()
    center = display.rect().center()
    assert display.grab().toImage().pixelColor(center) == QColor("red")

    display.show_mode("ATTRACT")
    display.poll()
    assert display.grab().toImage().pixelColor(0, 0) == QColor("black")

    QTest.keyClick(display, Qt.Key.Key_Escape)
    assert not display.poll()


def test_display_rejects_missing_splash(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    with pytest.raises(ValueError, match="Unable to load boot splash image"):
        DisplayManager(tmp_path / "missing.jpg")


def test_display_requires_graphical_session_on_linux(tmp_path, monkeypatch) -> None:
    import pinballengine.presentation.display_manager as display_module

    monkeypatch.setattr(display_module.sys, "platform", "linux")
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="requires a graphical session"):
        DisplayManager(tmp_path / "splash.jpg")


def test_application_runs_display_through_boot(monkeypatch) -> None:
    import pinballengine.presentation.display_manager as display_module

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    shown_modes = []

    class TestDisplay(DisplayManager):
        def start(self) -> None:
            super().start()
            QTimer.singleShot(2_200, self.close)

        def show_mode(self, mode: str) -> None:
            shown_modes.append(mode)
            super().show_mode(mode)

    monkeypatch.setattr(display_module, "DisplayManager", TestDisplay)
    application = PinballApplication(display=True)
    application.run()

    assert shown_modes == ["ATTRACT"]
    assert application.mode_controller.mode is AppMode.ATTRACT
    assert application.is_running is False
