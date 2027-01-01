"""Archived project list and read-only project view."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.domain import TASK_STATUS_LABELS
from pmdesktop.services.errors import DomainError
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.export_excel import export_project_excel
from pmdesktop.ui.gantt_page import GanttPage
from pmdesktop.ui.layout import polish_dialog, polish_page
from pmdesktop.ui.theme import current_theme
from pmdesktop.ui.tokens import STATUS_BADGE
from pmdesktop.ui.widgets.empty_state import EmptyState

DETAIL_TABS = (("tasks", "任务"), ("gantt", "甘特图"), ("costs", "费用"), ("attachments", "附件"))


def confirm_archive(parent, project_name: str) -> bool:
    dialog = QDialog(parent)
    dialog.setObjectName("ArchiveConfirmDialog")
    dialog.setWindowTitle("归档项目")
    dialog.resize(420, 180)
    title = QLabel("归档项目")
    title.setObjectName("PageTitle")
    body = QLabel(f"归档「{project_name}」后，它会从总览、任务和甘特图中隐藏。费用统计仍会保留历史记录。之后可以在「归档」里恢复。")
    body.setWordWrap(True)
    cancel = QPushButton("取消")
    cancel.setObjectName("SecondaryButton")
    confirm = QPushButton("确认归档")
    cancel.clicked.connect(dialog.reject)
    confirm.clicked.connect(dialog.accept)
    buttons = QHBoxLayout()
    buttons.addStretch()
    buttons.addWidget(cancel)
    buttons.addWidget(confirm)
    layout = QVBoxLayout(dialog)
    layout.addWidget(title)
    layout.addWidget(body)
    layout.addLayout(buttons)
    polish_dialog(dialog)
    return dialog.exec() == QDialog.DialogCode.Accepted


def _clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()


def _shadow(widget: QWidget) -> None:
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(14)
    effect.setOffset(0, 2)
    effect.setColor(QColor(16, 40, 52, 36 if current_theme() != "dark" else 80))
    widget.setGraphicsEffect(effect)


def _pill(text: str, fg: str, bg: str) -> QLabel:
    label = QLabel(text)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setStyleSheet(
        f"color: {fg}; background: {bg}; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 600;"
    )
    return label


class ArchivePage(QWidget):
    dataChanged = Signal()

    def __init__(self, services: WorkspaceServices, parent=None):
        super().__init__(parent)
        self.services = services
        self.workspace_id: int | None = None
        self.project_id: int | None = None
        self._detail_tab = "tasks"

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_list())
        self.stack.addWidget(self._build_detail())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)

    def _build_list(self) -> QWidget:
        page = QWidget()
        heading = QLabel("归档")
        heading.setObjectName("PageTitle")
        subtitle = QLabel("已归档项目只读保存，可搜索后打开查看或恢复")
        subtitle.setObjectName("PageSubtitle")
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索已归档项目")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._fill_list)
        clear = QPushButton("清空")
        clear.setObjectName("SecondaryButton")
        clear.clicked.connect(self.search.clear)
        search_row = QHBoxLayout()
        search_row.addWidget(self.search, 1)
        search_row.addWidget(clear)

        self.list_host = QVBoxLayout()
        self.list_host.setSpacing(10)
        self.empty = EmptyState("还没有已归档项目。归档后的项目会出现在这里，可以搜索后查看或恢复。", icon="archive")
        list_wrap = QWidget()
        list_wrap.setLayout(self.list_host)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(list_wrap)

        layout = QVBoxLayout(page)
        layout.addWidget(heading)
        layout.addWidget(subtitle)
        layout.addLayout(search_row)
        layout.addWidget(self.empty)
        layout.addWidget(scroll, 1)
        polish_page(page)
        return page

    def _build_detail(self) -> QWidget:
        page = QWidget()
        back = QPushButton("返回归档列表")
        back.setObjectName("SecondaryButton")
        back.clicked.connect(self._show_list)
        self.detail_title = QLabel("已归档项目")
        self.detail_title.setObjectName("PageTitle")
        self.readonly_pill = _pill("只读", "#6b7280", "rgba(142, 142, 147, 0.18)")
        self.readonly_hint = QLabel("只读查看。恢复后才能修改任务、费用和附件。")
        self.readonly_hint.setObjectName("Muted")
        export_btn = QPushButton("导出 Excel")
        export_btn.setObjectName("SecondaryButton")
        export_btn.clicked.connect(self._export)
        restore = QPushButton("恢复")
        restore.clicked.connect(self._restore_current)

        title_row = QHBoxLayout()
        title_row.addWidget(self.detail_title)
        title_row.addWidget(self.readonly_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch()

        header = QHBoxLayout()
        header.addWidget(back)
        header.addLayout(title_row, 1)
        header.addWidget(export_btn)
        header.addWidget(restore)

        segmented = QFrame()
        segmented.setObjectName("Segmented")
        segment_row = QHBoxLayout(segmented)
        segment_row.setContentsMargins(3, 3, 3, 3)
        segment_row.setSpacing(2)
        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)
        self.tab_buttons: dict[str, QPushButton] = {}
        for key, label in DETAIL_TABS:
            button = QPushButton(label)
            button.setCheckable(True)
            button.setObjectName("SegmentButton")
            button.clicked.connect(lambda _checked=False, name=key: self.show_detail_tab(name))
            self.tab_group.addButton(button)
            self.tab_buttons[key] = button
            segment_row.addWidget(button)
        self.tab_buttons["tasks"].setChecked(True)

        self.task_host = QVBoxLayout()
        self.task_host.setSpacing(10)
        self.cost_host = QVBoxLayout()
        self.cost_host.setSpacing(10)
        self.attachment_host = QVBoxLayout()
        self.attachment_host.setSpacing(10)
        self.gantt = GanttPage(self.services, read_only=True)

        self.detail_stack = QStackedWidget()
        self.detail_stack.addWidget(self._scroll_host(self.task_host))
        self.detail_stack.addWidget(self.gantt)
        self.detail_stack.addWidget(self._scroll_host(self.cost_host))
        self.detail_stack.addWidget(self._scroll_host(self.attachment_host))

        layout = QVBoxLayout(page)
        layout.addLayout(header)
        layout.addWidget(self.readonly_hint)
        layout.addWidget(segmented, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.detail_stack, 1)
        polish_page(page)
        return page

    def _scroll_host(self, host: QVBoxLayout) -> QScrollArea:
        wrap = QWidget()
        host.addStretch()
        wrap.setLayout(host)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(wrap)
        return scroll

    def reload(self, workspace_id: int | None) -> None:
        self.workspace_id = workspace_id
        if self.project_id is not None and workspace_id is not None:
            project = self.services.projects.get(workspace_id, self.project_id)
            if project is None or project.get("status") != "archived":
                self.project_id = None
        if self.project_id is None:
            self._show_list()
        else:
            self._show_detail(self.project_id)
        self._fill_list()

    def _fill_list(self) -> None:
        _clear_layout(self.list_host)
        if self.workspace_id is None:
            self.empty.show()
            return
        query = self.search.text().strip().lower()
        rows = [
            row
            for row in self.services.projects.list_archived(self.workspace_id)
            if not query or query in str(row.get("name") or "").lower()
        ]
        self.empty.setVisible(not rows)
        if not rows:
            if query:
                self.empty.setText("没有匹配的已归档项目。换个名称再搜，或清空搜索。")
            else:
                self.empty.setText("还没有已归档项目。归档后的项目会出现在这里，可以搜索后查看或恢复。")
            self.empty.refresh_theme()
        for row in rows:
            self.list_host.addWidget(self._project_card(row))
        self.list_host.addStretch()

    def _project_card(self, row: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("SurfaceCard")
        dot = QLabel()
        dot.setFixedSize(10, 10)
        dot.setStyleSheet(f"background: {row.get('color') or '#0071e3'}; border-radius: 5px;")
        name = QLabel(row["name"])
        name.setObjectName("KanbanCardTitle")
        count = QLabel(f"{int(row.get('task_count') or 0)} 任务")
        count.setObjectName("Muted")
        start = row.get("start_date") or ""
        end = row.get("end_date") or ""
        if start and end:
            date_text = f"{start} – {end}"
        else:
            date_text = start or end or "未排期"
        dates = QLabel(date_text)
        dates.setObjectName("Muted")
        view = QPushButton("查看")
        view.setObjectName("TextButton")
        view.clicked.connect(lambda _checked=False, pid=int(row["id"]): self._show_detail(pid))
        restore = QPushButton("恢复")
        restore.setObjectName("TextButton")
        restore.clicked.connect(lambda _checked=False, pid=int(row["id"]): self._restore(pid))
        layout = QHBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(name)
        layout.addWidget(count)
        layout.addWidget(dates)
        layout.addStretch()
        layout.addWidget(view)
        layout.addWidget(restore)
        _shadow(card)
        return card

    def _show_list(self) -> None:
        self.project_id = None
        self.stack.setCurrentIndex(0)
        self._fill_list()

    def _show_detail(self, project_id: int) -> None:
        if self.workspace_id is None:
            return
        project = self.services.projects.get(self.workspace_id, project_id)
        if project is None or project.get("status") != "archived":
            self._show_list()
            return
        self.project_id = project_id
        self.detail_title.setText(project["name"])
        self._fill_tasks(project_id)
        anchor = project.get("start_date") or ""
        if not anchor:
            tasks = self.services.tasks.list(self.workspace_id, project_id)
            anchor = next((task.get("start_date") or task.get("end_date") or "" for task in tasks), "")
        if anchor:
            self.gantt.cursor = date.fromisoformat(anchor[:10])
        self.gantt.reload(self.workspace_id, project_id)
        self._fill_costs(project_id)
        self._fill_attachments(project_id)
        self.stack.setCurrentIndex(1)
        self.show_detail_tab(self._detail_tab)

    def show_detail_tab(self, name: str) -> None:
        keys = [key for key, _label in DETAIL_TABS]
        self._detail_tab = name if name in keys else "tasks"
        self.detail_stack.setCurrentIndex(keys.index(self._detail_tab))
        button = self.tab_buttons[self._detail_tab]
        button.setChecked(True)

    def _fill_tasks(self, project_id: int) -> None:
        _clear_layout(self.task_host)
        tasks = self.services.tasks.list(self.workspace_id, project_id)
        if not tasks:
            self.task_host.addWidget(EmptyState("这个项目还没有任务。", icon="list-todo"))
        for task in tasks:
            self.task_host.addWidget(self._task_card(task))
        self.task_host.addStretch()

    def _task_card(self, task: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("KanbanCard")
        name = QLabel(task["name"])
        name.setObjectName("KanbanCardTitle")
        status_key = task.get("status") or "todo"
        label, fg, bg = STATUS_BADGE.get(status_key, STATUS_BADGE["todo"])
        if current_theme() == "dark" and status_key in {"", "todo"}:
            fg, bg = "#e5e7eb", "rgba(255, 255, 255, 0.18)"
        pill = _pill(label or TASK_STATUS_LABELS.get(status_key, status_key), fg, bg)
        start = task.get("start_date") or ""
        end = task.get("end_date") or ""
        if start and end and start != end:
            date_text = f"{start} → {end}"
        else:
            date_text = start or end or "未排期"
        dates = QLabel(date_text)
        dates.setObjectName("Muted")
        progress_value = max(0, min(100, int(task.get("progress") or 0)))
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(progress_value)
        bar.setTextVisible(False)
        bar.setFixedHeight(6)
        percent = QLabel(f"{progress_value}%")
        percent.setObjectName("Muted")
        progress_row = QHBoxLayout()
        progress_row.addWidget(bar, 1)
        progress_row.addWidget(percent)
        meta = QHBoxLayout()
        meta.addWidget(pill, 0, Qt.AlignmentFlag.AlignLeft)
        meta.addStretch()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        layout.addWidget(name)
        layout.addLayout(meta)
        layout.addWidget(dates)
        layout.addLayout(progress_row)
        _shadow(card)
        return card

    def _fill_costs(self, project_id: int) -> None:
        _clear_layout(self.cost_host)
        costs = self.services.costs.list(self.workspace_id, project_id)
        if not costs:
            self.cost_host.addWidget(EmptyState("这个项目还没有费用记录。", icon="wallet"))
        for cost in costs:
            card = QFrame()
            card.setObjectName("SurfaceCard")
            name = QLabel(cost.get("name") or "")
            name.setObjectName("KanbanCardTitle")
            meta = QLabel(f"{cost.get('category') or ''} · {cost.get('spent_at') or ''}")
            meta.setObjectName("Muted")
            amount = QLabel(f"¥{float(cost.get('amount') or 0):.2f}")
            row = QHBoxLayout(card)
            row.setContentsMargins(14, 12, 14, 12)
            text = QVBoxLayout()
            text.addWidget(name)
            text.addWidget(meta)
            row.addLayout(text, 1)
            row.addWidget(amount)
            _shadow(card)
            self.cost_host.addWidget(card)
        self.cost_host.addStretch()

    def _fill_attachments(self, project_id: int) -> None:
        _clear_layout(self.attachment_host)
        rows = []
        for task in self.services.tasks.list(self.workspace_id, project_id):
            for item in self.services.attachments.list_for_entity(self.workspace_id, "task", int(task["id"])):
                rows.append((item, f"任务 · {task['name']}"))
        for cost in self.services.costs.list(self.workspace_id, project_id):
            for item in self.services.attachments.list_for_entity(self.workspace_id, "cost", int(cost["id"])):
                rows.append((item, f"费用 · {cost.get('name') or ''}"))
        if not rows:
            self.attachment_host.addWidget(EmptyState("这个项目还没有附件。", icon="paperclip"))
        for item, owner in rows:
            card = QFrame()
            card.setObjectName("SurfaceCard")
            name = QLabel(item.get("original_name") or "")
            name.setObjectName("KanbanCardTitle")
            meta = QLabel(f"{owner} · {int(item.get('size') or 0)} 字节")
            meta.setObjectName("Muted")
            layout = QVBoxLayout(card)
            layout.setContentsMargins(14, 12, 14, 12)
            layout.addWidget(name)
            layout.addWidget(meta)
            _shadow(card)
            self.attachment_host.addWidget(card)
        self.attachment_host.addStretch()

    def _export(self) -> None:
        export_project_excel(self, self.services, self.workspace_id, self.project_id)

    def _restore_current(self) -> None:
        if self.project_id is not None:
            self._restore(self.project_id)

    def _restore(self, project_id: int) -> None:
        if self.workspace_id is None:
            return
        project = self.services.projects.get(self.workspace_id, project_id)
        if project is None:
            return
        confirm = QMessageBox.question(self, "恢复项目", f"恢复「{project['name']}」并重新显示在默认视图中？")
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            self.services.projects.restore(self.workspace_id, project_id)
        except DomainError as exc:
            QMessageBox.warning(self, "无法恢复", str(exc))
            return
        self.project_id = None
        self.reload(self.workspace_id)
        self.dataChanged.emit()
