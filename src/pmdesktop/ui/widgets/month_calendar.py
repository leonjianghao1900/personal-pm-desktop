"""Native month calendar that highlights task deadline dates."""

from __future__ import annotations

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import (
    QCalendarWidget,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.domain import TASK_STATUS_LABELS


class MonthCalendar(QWidget):
    dateSelected = Signal(str)
    taskActivated = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._deadlines: set[str] = set()
        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(True)
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.clicked.connect(self._on_clicked)
        self.calendar.currentPageChanged.connect(lambda *_: self._apply_highlights())

        self.today_btn = QPushButton("回到本月 / Today")
        self.today_btn.setObjectName("SecondaryButton")
        self.today_btn.clicked.connect(self.go_today)

        self.day_label = QLabel("选择日期查看当天任务")
        self.day_label.setObjectName("Muted")
        self.task_list = QListWidget()
        self.task_list.itemDoubleClicked.connect(self._activate_task)

        header = QHBoxLayout()
        title = QLabel("月度任务日历")
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.today_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(header)
        layout.addWidget(self.calendar)
        layout.addWidget(self.day_label)
        layout.addWidget(self.task_list)

    def set_deadlines(self, dates: set[str]) -> None:
        self._deadlines = set(dates)
        self._apply_highlights()

    def show_tasks(self, day: str, tasks: list[dict]) -> None:
        self.day_label.setText(f"{day} 的任务" if tasks else f"{day} 没有任务")
        self.task_list.clear()
        for task in tasks:
            status = TASK_STATUS_LABELS.get(task.get("status"), task.get("status") or "")
            project = task.get("project_name") or ""
            item = QListWidgetItem(f"{project} · {task['name']}  [{status}]")
            item.setData(Qt.ItemDataRole.UserRole, int(task["id"]))
            self.task_list.addItem(item)

    def go_today(self) -> None:
        today = QDate.currentDate()
        self.calendar.setSelectedDate(today)
        self.calendar.setCurrentPage(today.year(), today.month())
        self._on_clicked(today)

    def selected_iso(self) -> str:
        selected = self.calendar.selectedDate()
        return f"{selected.year():04d}-{selected.month():02d}-{selected.day():02d}"

    def _on_clicked(self, qdate: QDate) -> None:
        iso = f"{qdate.year():04d}-{qdate.month():02d}-{qdate.day():02d}"
        self.dateSelected.emit(iso)

    def _activate_task(self, item: QListWidgetItem) -> None:
        self.taskActivated.emit(int(item.data(Qt.ItemDataRole.UserRole)))

    def _apply_highlights(self) -> None:
        self.calendar.setDateTextFormat(QDate(), QTextCharFormat())
        fmt = QTextCharFormat()
        fmt.setBackground(QColor("#d6e8fb"))
        fmt.setForeground(QColor("#0071e3"))
        fmt.setFontWeight(700)
        year = self.calendar.yearShown()
        month = self.calendar.monthShown()
        for iso in self._deadlines:
            try:
                y, m, d = (int(part) for part in iso.split("-"))
            except ValueError:
                continue
            if y == year and m == month:
                self.calendar.setDateTextFormat(QDate(y, m, d), fmt)
