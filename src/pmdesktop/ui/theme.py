from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication


def load_qss(theme: str) -> str:
    name = "dark.qss" if theme == "dark" else "light.qss"
    path = Path(__file__).resolve().parent / "themes" / name
    return path.read_text(encoding="utf-8")


def apply_theme(app: QApplication, theme: str) -> None:
    app.setStyleSheet(load_qss(theme))
