"""Friendly empty-state with a large icon."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from pmdesktop.ui.icons import tinted_pixmap
from pmdesktop.ui.theme import current_theme
from pmdesktop.ui.tokens import palette


class EmptyState(QWidget):
    def __init__(self, text: str, parent=None, *, icon: str = "inbox"):
        super().__init__(parent)
        self.setObjectName("EmptyState")
        self._icon_name = icon
        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label = QLabel(text)
        self.label.setObjectName("Muted")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 16, 12, 16)
        layout.addWidget(self.icon)
        layout.addWidget(self.label)
        self.setMinimumHeight(96)
        self.refresh_theme()

    def setText(self, text: str) -> None:  # noqa: N802 — keep QLabel-like API
        self.label.setText(text)

    def text(self) -> str:
        return self.label.text()

    def refresh_theme(self) -> None:
        colors = palette(current_theme())
        self.icon.setPixmap(tinted_pixmap(self._icon_name, colors["accent"], 36))
