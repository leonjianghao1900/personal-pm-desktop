"""Dashboard page: metrics, calendar, project progress, expense trend."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.layout import polish_page
from pmdesktop.ui.widgets.empty_state import EmptyState
from pmdesktop.ui.widgets.expense_chart import ExpenseBarChart
from pmdesktop.ui.widgets.metric_card import MetricCard
from pmdesktop.ui.widgets.month_calendar import MonthCalendar
from pmdesktop.util import today_local


class DashboardPage(QWidget):
    openTask = Signal(int)
    openProject = Signal(int)

    def __init__(self, services: WorkspaceServices, parent=None):
        super().__init__(parent)
        self.services = services
        self.workspace_id: int | None = None

        heading = QLabel("总览")
        heading.setObjectName("PageTitle")

        self.card_projects = MetricCard("项目数")
        self.card_active = MetricCard("进行中任务")
        self.card_delayed = MetricCard("延期任务")
        self.card_spend = MetricCard("本月支出")
        cards = QHBoxLayout()
        cards.setSpacing(12)
        for card in (self.card_projects, self.card_active, self.card_delayed, self.card_spend):
            cards.addWidget(card)

        self.calendar = MonthCalendar()
        self.calendar.dateSelected.connect(self._show_day)
        self.calendar.taskActivated.connect(self.openTask.emit)

        progress_title = QLabel("项目进度")
        progress_title.setObjectName("SectionTitle")
        self.progress_host = QVBoxLayout()
        self.progress_host.setSpacing(10)
        progress_wrap = QWidget()
        progress_wrap.setLayout(self.progress_host)
        self.progress_empty = EmptyState("还没有项目。去项目页创建第一个示例项目吧。")

        trend_title = QLabel("月度费用趋势")
        trend_title.setObjectName("SectionTitle")
        chart_card = QFrame()
        chart_card.setObjectName("SurfaceCard")
        chart_layout = QVBoxLayout(chart_card)
        chart_layout.setContentsMargins(12, 8, 12, 12)
        self.chart = ExpenseBarChart()
        self.chart.set_empty_text("还没有费用记录")
        chart_layout.addWidget(self.chart)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.addWidget(heading)
        body_layout.addLayout(cards)
        body_layout.addWidget(self.calendar)
        body_layout.addWidget(progress_title)
        body_layout.addWidget(progress_wrap)
        body_layout.addWidget(self.progress_empty)
        body_layout.addWidget(trend_title)
        body_layout.addWidget(chart_card)
        body_layout.addStretch()
        polish_page(body)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)

    def reload(self, workspace_id: int | None) -> None:
        self.workspace_id = workspace_id
        self._clear_progress()
        if workspace_id is None:
            self.card_projects.set_value("—")
            self.card_active.set_value("—")
            self.card_delayed.set_value("—")
            self.card_spend.set_value("—")
            self.calendar.set_deadlines(set())
            self.calendar.set_tasks([])
            self.calendar.show_tasks(today_local().isoformat(), [])
            self.chart.set_data([])
            self.progress_empty.show()
            return
        overview = self.services.dashboard.overview(workspace_id)
        self.card_projects.set_value(str(overview["project_count"]))
        self.card_active.set_value(str(overview["active_task_count"]))
        self.card_delayed.set_value(str(overview["delayed_task_count"]))
        self.card_active.refresh_theme()
        self.card_delayed.refresh_theme()
        self.card_spend.set_value(f"¥{overview['this_month_cost']:.2f}")
        self.calendar.set_deadlines(self.services.dashboard.deadline_dates(workspace_id))
        active_ids = {int(project["id"]) for project in self.services.projects.list_active(workspace_id)}
        self.calendar.set_tasks(
            [task for task in self.services.tasks.list(workspace_id) if int(task["project_id"]) in active_ids]
        )
        selected = self.calendar.selected_iso()
        self._show_day(selected)
        for project in overview["projects"]:
            self.progress_host.addWidget(self._project_row(project))
        self.progress_empty.setVisible(not overview["projects"])
        self.chart.set_data(self.services.dashboard.monthly_expense_trend(workspace_id))

    def apply_theme(self, theme: str) -> None:
        if theme == "dark":
            self.chart.set_theme_colors(bar="#0071e3", axis="#9ca3af", text="#e6e6ea")
        else:
            self.chart.set_theme_colors(bar="#0071e3", axis="#6b7280", text="#1d1d1f")
        self.calendar.refresh_theme()
        for card in (self.card_projects, self.card_active, self.card_delayed, self.card_spend):
            card.refresh_theme()

    def _show_day(self, day: str) -> None:
        if self.workspace_id is None:
            self.calendar.show_tasks(day, [])
            return
        tasks = self.services.dashboard.tasks_on_date(self.workspace_id, date.fromisoformat(day))
        self.calendar.show_tasks(day, tasks)

    def _clear_progress(self) -> None:
        while self.progress_host.count():
            item = self.progress_host.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _project_row(self, project: dict) -> QWidget:
        frame = QFrame()
        frame.setObjectName("SurfaceCard")
        color = QLabel("●")
        color.setStyleSheet(f"color: {project['color']}; font-size: 16px; background: transparent;")
        name = QLabel(project["name"])
        counts = QLabel(f"{project['task_done']}/{project['task_total']} 完成")
        counts.setObjectName("Muted")
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(int(project["progress"]))
        next_due = project.get("next_due_task")
        due_text = (
            f"下个截止：{next_due['name']}（{next_due['end_date']}）" if next_due else "暂无即将到期任务"
        )
        due = QLabel(due_text)
        due.setObjectName("Muted")
        top = QHBoxLayout()
        top.addWidget(color)
        top.addWidget(name)
        top.addStretch()
        top.addWidget(counts)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.addLayout(top)
        layout.addWidget(bar)
        layout.addWidget(due)
        frame.mousePressEvent = lambda _event, pid=int(project["id"]): self.openProject.emit(pid)  # type: ignore[method-assign]
        return frame
