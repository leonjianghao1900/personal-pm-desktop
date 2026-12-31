"""Native QPainter pie chart for cost category share."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget


class CategoryPieChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list[dict] = []
        self._text = QColor("#1d1d1f")
        self._muted = QColor("#8e8e93")
        self.setMinimumHeight(180)

    def set_theme_colors(self, *, text: str, muted: str) -> None:
        self._text = QColor(text)
        self._muted = QColor(muted)
        self.update()

    def set_data(self, rows: list[dict]) -> None:
        self._rows = [row for row in rows if float(row.get("total") or 0) > 0]
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        rect = self.rect().adjusted(12, 12, -12, -12)
        if not self._rows:
            painter.setPen(self._muted)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "还没有费用记录")
            painter.end()
            return

        total = sum(float(row.get("total") or 0) for row in self._rows) or 1.0
        size = min(rect.height(), max(rect.width() // 2, 80))
        pie = QRectF(rect.left(), rect.top() + (rect.height() - size) / 2, size, size)
        start = 90 * 16
        for row in self._rows:
            span = int(-float(row.get("total") or 0) / total * 360 * 16)
            painter.setBrush(QColor(row.get("color") or "#8e8e93"))
            painter.setPen(QPen(QColor("#ffffff"), 1))
            painter.drawPie(pie, start, span)
            start += span

        font = QFont(self.font())
        font.setPointSize(9)
        painter.setFont(font)
        legend_x = int(pie.right() + 16)
        legend_y = rect.top()
        for row in self._rows:
            painter.fillRect(legend_x, legend_y + 4, 10, 10, QColor(row.get("color") or "#8e8e93"))
            painter.setPen(self._text)
            label = f"{row.get('name') or ''}  ¥{float(row.get('total') or 0):.2f}"
            painter.drawText(legend_x + 16, legend_y + 14, label)
            legend_y += 20
        painter.end()
