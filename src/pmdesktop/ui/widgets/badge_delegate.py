"""Paint status/priority pills and a thin progress bar inside item views."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from pmdesktop.domain import PRIORITY_COLORS, PRIORITY_LABELS
from pmdesktop.ui.theme import current_theme
from pmdesktop.ui.tokens import STATUS_BADGE, palette, qcolor

ROLE_STATUS = Qt.ItemDataRole.UserRole + 1
ROLE_PRIORITY = Qt.ItemDataRole.UserRole + 2
ROLE_PROGRESS = Qt.ItemDataRole.UserRole + 3


def _pill_colors(kind: str, key: str) -> tuple[str, str, str]:
    if kind == "status":
        label, fg, bg = STATUS_BADGE.get(key, STATUS_BADGE["todo"])
        if current_theme() == "dark" and key in {"", "todo"}:
            return label, "#d1d5db", "rgba(255, 255, 255, 0.12)"
        return label, fg, bg
    label = PRIORITY_LABELS.get(key, key)
    fg = PRIORITY_COLORS.get(key, "#8e8e93")
    bg = {
        "low": "rgba(142, 142, 147, 0.16)",
        "normal": "rgba(0, 113, 227, 0.15)",
        "high": "rgba(255, 149, 0, 0.20)",
        "urgent": "rgba(255, 59, 48, 0.16)",
    }.get(key, "rgba(142, 142, 147, 0.16)")
    return label, fg, bg


class BadgeDelegate(QStyledItemDelegate):
    def __init__(self, *, status_column: int | None = None, priority_column: int | None = None, progress_column: int | None = None, parent=None):
        super().__init__(parent)
        self.status_column = status_column
        self.priority_column = priority_column
        self.progress_column = progress_column

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:  # noqa: N802
        hint = super().sizeHint(option, index)
        return QSize(hint.width(), max(hint.height(), 40))

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:  # noqa: N802
        column = index.column()
        if column == self.status_column:
            self._paint_pill(painter, option, index, "status", ROLE_STATUS)
            return
        if column == self.priority_column:
            self._paint_pill(painter, option, index, "priority", ROLE_PRIORITY)
            return
        if column == self.progress_column:
            self._paint_progress(painter, option, index)
            return
        super().paint(painter, option, index)

    def _paint_pill(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex, kind: str, role) -> None:
        self.initStyleOption(option, index)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, option.palette.highlight())
        key = index.data(role) or ""
        label, fg, bg = _pill_colors(kind, str(key))
        if not key:
            label = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        font = QFont(option.font)
        font.setPointSize(11)
        font.setBold(True)
        metrics = QFontMetrics(font)
        text_w = metrics.horizontalAdvance(label) + 16
        pill = QRect(0, 0, text_w, 22)
        pill.moveCenter(option.rect.center())
        pill.moveLeft(option.rect.left() + 8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qcolor(bg))
        painter.drawRoundedRect(pill, 11, 11)
        painter.setFont(font)
        painter.setPen(QColor(fg))
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()

    def _paint_progress(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, option.palette.highlight())
        value = index.data(ROLE_PROGRESS)
        try:
            progress = max(0, min(100, int(value)))
        except (TypeError, ValueError):
            progress = 0
        colors = palette(current_theme())
        track = option.rect.adjusted(8, 17, -46, -17)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qcolor(colors["fill"]))
        painter.drawRoundedRect(track, 3, 3)
        if progress:
            fill = QRect(track)
            fill.setWidth(max(int(track.width() * progress / 100), 4))
            painter.setBrush(QColor("#0071e3"))
            painter.drawRoundedRect(fill, 3, 3)
        painter.setPen(QPen(qcolor(colors["text_secondary"])))
        font = QFont(option.font)
        font.setPointSize(11)
        painter.setFont(font)
        painter.drawText(
            QRect(option.rect.right() - 42, option.rect.top(), 38, option.rect.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            f"{progress}%",
        )
        painter.restore()
