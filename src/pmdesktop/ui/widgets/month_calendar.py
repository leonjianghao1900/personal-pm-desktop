"""Custom month calendar inspired by the web dashboard, without QCalendarWidget."""

from __future__ import annotations

import calendar
from datetime import date

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.domain import TASK_STATUS_COLORS, TASK_STATUS_LABELS
from pmdesktop.ui.icons import lucide_icon
from pmdesktop.ui.theme import current_theme
from pmdesktop.ui.tokens import palette, qcolor
from pmdesktop.ui.widgets.empty_state import EmptyState
from pmdesktop.util import today_local

WEEKDAYS = ("日", "一", "二", "三", "四", "五", "六")


class DayCell(QWidget):
    clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("CalendarDay")
        self.iso = ""
        self.day = 0
        self.in_month = False
        self.is_today = False
        self.is_selected = False
        self.is_weekend = False
        self.marks: list[str] = []
        self.setMinimumHeight(58)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)

    def configure(
        self,
        *,
        iso: str,
        day: int,
        in_month: bool,
        is_today: bool,
        is_selected: bool,
        is_weekend: bool,
        marks: list[str],
    ) -> None:
        self.iso = iso
        self.day = day
        self.in_month = in_month
        self.is_today = is_today
        self.is_selected = is_selected
        self.is_weekend = is_weekend
        self.marks = marks[:3]
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.iso:
            self.clicked.emit(self.iso)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        colors = palette(current_theme())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(3, 3, -3, -3)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        if self.is_selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor(colors["accent_soft"]))
            painter.drawRoundedRect(rect, 10, 10)
        elif self.in_month:
            painter.setPen(Qt.PenStyle.NoPen)
            fill = qcolor(colors["card"])
            fill.setAlpha(90 if current_theme() == "dark" else 160)
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, 10, 10)

        day_color = qcolor(colors["text"] if self.in_month else colors["text_tertiary"])
        if self.in_month and self.is_weekend and not self.is_today:
            day_color = qcolor(colors["weekend"])
        if self.is_today:
            day_color = QColor("#ffffff")
        font = QFont(self.font())
        font.setPointSize(11)
        font.setBold(self.is_today or self.is_selected)
        painter.setFont(font)
        badge = QRect(rect.left() + 8, rect.top() + 6, 22, 22)
        if self.is_today:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor(colors["today"]))
            painter.drawEllipse(badge)
        painter.setPen(day_color)
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(self.day) if self.day else "")

        y = rect.top() + 34
        for color in self.marks:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor(color))
            painter.drawRoundedRect(rect.left() + 8, y, rect.width() - 16, 6, 3, 3)
            y += 9
        painter.end()


class MonthCalendar(QFrame):
    dateSelected = Signal(str)
    taskActivated = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SurfaceCard")
        self._deadlines: set[str] = set()
        self._tasks: list[dict] = []
        today = today_local()
        self._year = today.year
        self._month = today.month
        self._selected = today
        self._cells: list[DayCell] = []

        title = QLabel("月度任务日历")
        title.setObjectName("SectionTitle")
        self.month_label = QLabel()
        self.month_label.setObjectName("SectionTitle")
        self.prev_btn = QPushButton()
        self.prev_btn.setObjectName("SecondaryButton")
        self.prev_btn.setFixedSize(32, 32)
        self.prev_btn.clicked.connect(self.prev_month)
        self.next_btn = QPushButton()
        self.next_btn.setObjectName("SecondaryButton")
        self.next_btn.setFixedSize(32, 32)
        self.next_btn.clicked.connect(self.next_month)
        self.today_btn = QPushButton("回到本月")
        self.today_btn.setObjectName("TextButton")
        self.today_btn.clicked.connect(self.go_today)

        header = QHBoxLayout()
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.prev_btn)
        header.addWidget(self.month_label)
        header.addWidget(self.next_btn)
        header.addWidget(self.today_btn)

        weekday_row = QHBoxLayout()
        weekday_row.setSpacing(4)
        self._weekday_labels: list[QLabel] = []
        for index, name in enumerate(WEEKDAYS):
            label = QLabel(name)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setObjectName("Muted")
            if index in {0, 6}:
                label.setProperty("weekend", True)
            weekday_row.addWidget(label, 1)
            self._weekday_labels.append(label)

        grid_host = QWidget()
        self.grid = QGridLayout(grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(4)
        for index in range(42):
            cell = DayCell()
            cell.clicked.connect(self._select_iso)
            self._cells.append(cell)
            self.grid.addWidget(cell, index // 7, index % 7)

        self.day_label = QLabel("选择日期查看当天任务")
        self.day_label.setObjectName("Muted")
        self.task_list = QListWidget()
        self.task_list.setMinimumHeight(72)
        self.task_list.setMaximumHeight(120)
        self.task_list.itemDoubleClicked.connect(self._activate_task)
        self.empty_state = EmptyState("这一天还没有任务，换一天看看，或去任务页新建。")
        self.empty_state.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addLayout(header)
        layout.addLayout(weekday_row)
        layout.addWidget(grid_host)
        layout.addWidget(self.day_label)
        layout.addWidget(self.task_list)
        layout.addWidget(self.empty_state)
        self.refresh_theme()
        self._rebuild()

    def refresh_theme(self) -> None:
        colors = palette(current_theme())
        self.prev_btn.setIcon(lucide_icon("chevron-left", colors["text"], 16))
        self.next_btn.setIcon(lucide_icon("chevron-right", colors["text"], 16))
        for cell in self._cells:
            cell.update()

    def set_deadlines(self, dates: set[str]) -> None:
        self._deadlines = set(dates)
        self._rebuild()

    def set_tasks(self, tasks: list[dict]) -> None:
        self._tasks = list(tasks)
        self._rebuild()

    def show_tasks(self, day: str, tasks: list[dict]) -> None:
        self.day_label.setText(f"{day} 的任务")
        self.task_list.clear()
        if not tasks:
            self.task_list.hide()
            self.empty_state.setText(f"{day} 没有任务。可以换一天看看，或去任务页新建。")
            self.empty_state.show()
            return
        self.empty_state.hide()
        self.task_list.show()
        for task in tasks:
            status = TASK_STATUS_LABELS.get(task.get("status"), task.get("status") or "")
            project = task.get("project_name") or ""
            item = QListWidgetItem(f"{project} · {task['name']}  [{status}]")
            item.setData(Qt.ItemDataRole.UserRole, int(task["id"]))
            self.task_list.addItem(item)

    def go_today(self) -> None:
        today = today_local()
        self._year = today.year
        self._month = today.month
        self._selected = today
        self._rebuild()
        self.dateSelected.emit(self.selected_iso())

    def selected_iso(self) -> str:
        return self._selected.isoformat()

    def prev_month(self) -> None:
        month = self._month - 1
        year = self._year
        if month == 0:
            month = 12
            year -= 1
        self._year, self._month = year, month
        self._rebuild()

    def next_month(self) -> None:
        month = self._month + 1
        year = self._year
        if month == 13:
            month = 1
            year += 1
        self._year, self._month = year, month
        self._rebuild()

    def _select_iso(self, iso: str) -> None:
        self._selected = date.fromisoformat(iso)
        self._year = self._selected.year
        self._month = self._selected.month
        self._rebuild()
        self.dateSelected.emit(iso)

    def _activate_task(self, item: QListWidgetItem) -> None:
        self.taskActivated.emit(int(item.data(Qt.ItemDataRole.UserRole)))

    def _tasks_on(self, day: date) -> list[dict]:
        key = day.isoformat()
        found = []
        for task in self._tasks:
            if task.get("status") == "cancelled":
                continue
            end = (task.get("end_date") or "")[:10]
            start = (task.get("start_date") or "")[:10]
            in_range = bool(start) and start <= key <= (end or start)
            is_due = end == key
            if in_range or is_due or key in self._deadlines and end == key:
                found.append(task)
        return found

    def _rebuild(self) -> None:
        self.month_label.setText(f"{self._year}年{self._month}月")
        today = today_local()
        first = date(self._year, self._month, 1)
        lead = (first.weekday() + 1) % 7  # Sunday-first, matching the web calendar
        days_in_month = calendar.monthrange(self._year, self._month)[1]
        for index, cell in enumerate(self._cells):
            day_num = index - lead + 1
            in_month = 1 <= day_num <= days_in_month
            current = date(self._year, self._month, day_num) if in_month else None
            if not in_month:
                # show adjacent month days faintly
                if day_num < 1:
                    prev_month = self._month - 1 or 12
                    prev_year = self._year - 1 if self._month == 1 else self._year
                    current = date(prev_year, prev_month, calendar.monthrange(prev_year, prev_month)[1] + day_num)
                else:
                    next_month = 1 if self._month == 12 else self._month + 1
                    next_year = self._year + 1 if self._month == 12 else self._year
                    current = date(next_year, next_month, day_num - days_in_month)
            assert current is not None
            marks = []
            for task in self._tasks_on(current):
                marks.append(TASK_STATUS_COLORS.get(task.get("status"), "#8e8e93"))
            if not marks and current.isoformat() in self._deadlines:
                marks.append("#0071e3")
            cell.configure(
                iso=current.isoformat(),
                day=current.day,
                in_month=in_month,
                is_today=current == today,
                is_selected=current == self._selected,
                is_weekend=current.weekday() >= 5,
                marks=marks,
            )
