from __future__ import annotations

from PySide6.QtWidgets import QApplication

from pmdesktop.platform.resources import theme_file


def load_qss(theme: str) -> str:
    name = "dark.qss" if theme == "dark" else "light.qss"
    return theme_file(name).read_text(encoding="utf-8")


def apply_theme(app: QApplication, theme: str) -> None:
    app.setStyleSheet(load_qss(theme))
