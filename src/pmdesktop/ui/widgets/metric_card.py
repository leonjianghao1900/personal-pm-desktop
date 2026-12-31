"""Dashboard metric card with brand badge, hint, and hover shadow."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from pmdesktop.ui.theme import current_theme
from pmdesktop.ui.tokens import palette


class Sparkline(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._values: list[float] = []
        self.setFixedHeight(22)
        self.hide()

    def set_values(self, values: list[float]) -> None:
        self._values = [float(v) for v in values]
        self.setVisible(len(self._values) >= 2)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        if len(self._values) < 2:
            return
        from PySide6.QtGui import QPainter, QPen

        colors = palette(current_theme())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        lo = min(self._values)
        hi = max(self._values)
        span = (hi - lo) or 1.0
        w = max(self.width() - 2, 1)
        h = max(self.height() - 4, 1)
        points = []
        for index, value in enumerate(self._values):
            x = 1 + index * w / (len(self._values) - 1)
            y = 2 + (1 - (value - lo) / span) * h
            points.append((x, y))
        pen = QPen(QColor(colors["gold"]))
        pen.setWidth(2)
        painter.setPen(pen)
        for start, end in zip(points, points[1:]):
            painter.drawLine(int(start[0]), int(start[1]), int(end[0]), int(end[1]))
        painter.end()


class MetricCard(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("MetricCard")
        self._title = title
        emoji = {
            "项目数": "📁",
            "进行中任务": "🔵",
            "延期任务": "⚠️",
            "本月支出": "💰",
            "总支出": "💰",
            "笔数": "🧾",
            "本月": "📅",
            "单笔最高": "⬆️",
        }.get(title, "•")
        self.badge = QLabel(emoji)
        self.badge.setFixedSize(18, 18)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = QLabel(title)
        self.title.setObjectName("MetricLabel")
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(4)
        title_row.addWidget(self.badge)
        title_row.addWidget(self.title, 1)
        self.value = QLabel("0")
        self.value.setObjectName("MetricValue")
        self.hint = QLabel("")
        self.hint.setObjectName("MetricHint")
        self.hint.hide()
        self.spark = Sparkline()
        text = QVBoxLayout(self)
        text.setContentsMargins(16, 14, 16, 14)
        text.setSpacing(4)
        text.addLayout(title_row)
        text.addWidget(self.value)
        text.addWidget(self.hint)
        text.addWidget(self.spark)
        self._apply_shadow(False)
        self.refresh_theme()

    def set_value(self, text: str) -> None:
        self.value.setText(text)

    def set_hint(self, text: str | None) -> None:
        if text:
            self.hint.setText(text)
            self.hint.show()
        else:
            self.hint.clear()
            self.hint.hide()

    def set_sparkline(self, values: list[float] | None) -> None:
        self.spark.set_values(values or [])

    def refresh_theme(self) -> None:
        colors = palette(current_theme())
        value_color = colors["text"]
        if self._title == "进行中任务":
            value_color = "#0071e3"
        elif self._title == "延期任务":
            value_color = "#ff9500"
        self.value.setStyleSheet(f"color: {value_color}; background: transparent; font-size: 30px; font-weight: 700;")
        self.badge.setStyleSheet("background: transparent; font-size: 14px;")

    def enterEvent(self, event) -> None:  # noqa: N802
        self._apply_shadow(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._apply_shadow(False)
        super().leaveEvent(event)

    def _apply_shadow(self, hover: bool) -> None:
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(22 if hover else 14)
        shadow.setOffset(0, 6 if hover else 3)
        shadow.setColor(QColor(16, 40, 52, 50 if hover else 28))
        self.setGraphicsEffect(shadow)
