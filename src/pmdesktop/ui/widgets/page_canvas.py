"""Paint the 应龙·云 page gradient behind desktop content."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QRadialGradient
from PySide6.QtWidgets import QWidget

from pmdesktop.ui.theme import current_theme


class PageCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PageCanvas")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        dark = current_theme() == "dark"
        base = QLinearGradient(0, 0, 0, rect.height())
        if dark:
            base.setColorAt(0, QColor("#0e0e10"))
            base.setColorAt(1, QColor("#1a1a1d"))
        else:
            base.setColorAt(0, QColor("#f5f5f7"))
            base.setColorAt(1, QColor("#ececf1"))
        painter.fillRect(rect, base)

        glow_a = QRadialGradient(QPointF(rect.width() * 0.15, 0), rect.width() * 0.55)
        glow_b = QRadialGradient(QPointF(rect.width() * 0.85, rect.height()), rect.width() * 0.55)
        if dark:
            glow_a.setColorAt(0, QColor(30, 58, 95, 180))
            glow_b.setColorAt(0, QColor(58, 31, 63, 180))
        else:
            glow_a.setColorAt(0, QColor("#c7e0ff"))
            glow_b.setColorAt(0, QColor("#ffd6e7"))
        glow_a.setColorAt(1, QColor(0, 0, 0, 0))
        glow_b.setColorAt(1, QColor(0, 0, 0, 0))
        painter.fillRect(rect, glow_a)
        painter.fillRect(rect, glow_b)
        painter.end()
