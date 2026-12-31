from __future__ import annotations

from PySide6.QtWidgets import QApplication

from pmdesktop.platform.resources import theme_file

_CURRENT_THEME = "light"


def current_theme() -> str:
    return _CURRENT_THEME


def load_qss(theme: str) -> str:
    name = "dark.qss" if theme == "dark" else "light.qss"
    return theme_file(name).read_text(encoding="utf-8")


def apply_theme(app: QApplication, theme: str) -> None:
    global _CURRENT_THEME
    _CURRENT_THEME = "dark" if theme == "dark" else "light"
    app.setProperty("pmTheme", _CURRENT_THEME)
    app.setStyleSheet(load_qss(_CURRENT_THEME))
