"""Native QPainter bar chart for monthly expenses."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget


class ExpenseBarChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list[dict] = []
        self._bar = QColor("#0071e3")
        self._axis = QColor("#8e8e93")
        self._text = QColor("#1d1d1f")
        self._empty_text = "暂无费用数据"
        self.setMinimumHeight(180)

    def set_theme_colors(self, *, bar: str, axis: str, text: str) -> None:
        self._bar = QColor(bar)
        self._axis = QColor(axis)
        self._text = QColor(text)
        self.update()

    def set_empty_text(self, text: str) -> None:
        self._empty_text = text
        self.update()

    def set_data(self, rows: list[dict]) -> None:
        self._rows = list(rows)
        self.update()

    def _has_values(self) -> bool:
        return any(float(row.get("total") or 0) > 0 for row in self._rows)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(12, 12, -12, -12)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        if not self._has_values():
            painter.setPen(self._axis)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._empty_text)
            painter.end()
            return

        max_total = max((float(row.get("total") or 0) for row in self._rows), default=0.0) or 1.0
        label_height = 22
        chart = QRect(rect.left(), rect.top(), rect.width(), rect.height() - label_height)
        painter.setPen(QPen(self._axis, 1))
        painter.drawLine(chart.left(), chart.bottom(), chart.right(), chart.bottom())

        count = len(self._rows)
        slot = max(chart.width() / count, 1)
        bar_width = max(int(slot * 0.55), 6)
        font = QFont(self.font())
        font.setPointSize(8)
        painter.setFont(font)

        for index, row in enumerate(self._rows):
            total = float(row.get("total") or 0)
            height = int((total / max_total) * max(chart.height() - 8, 1))
            x = int(chart.left() + index * slot + (slot - bar_width) / 2)
            y = chart.bottom() - height
            painter.fillRect(QRect(x, y, bar_width, max(height, 1 if total else 0)), self._bar)
            painter.setPen(self._text)
            label = str(row.get("month") or "")[2:].replace("-", "/")
            painter.drawText(
                QRect(int(chart.left() + index * slot), chart.bottom() + 2, int(slot), label_height),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                label,
            )
        painter.end()
