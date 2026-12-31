"""Dashboard metric card with brand badge, hint, and hover shadow."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from pmdesktop.ui.icons import tinted_pixmap
from pmdesktop.ui.theme import current_theme
from pmdesktop.ui.tokens import METRIC_ICONS, palette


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
        self.badge = QLabel()
        self.badge.setFixedSize(32, 32)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = QLabel(title)
        self.title.setObjectName("MetricLabel")
        self.value = QLabel("0")
        self.value.setObjectName("MetricValue")
        self.hint = QLabel("")
        self.hint.setObjectName("MetricHint")
        self.hint.hide()
        self.spark = Sparkline()
        text = QVBoxLayout()
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(2)
        text.addWidget(self.title)
        text.addWidget(self.value)
        text.addWidget(self.hint)
        text.addWidget(self.spark)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 14, 16, 14)
        row.setSpacing(12)
        row.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(text, 1)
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
        icon = METRIC_ICONS.get(self._title, "layout-dashboard")
        pix = tinted_pixmap(icon, colors["accent"], 18)
        self.badge.setPixmap(pix)
        self.badge.setStyleSheet(
            f"background: {colors['accent_soft']}; border-radius: 10px;"
        )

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
