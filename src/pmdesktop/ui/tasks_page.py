"""Task list aligned with 应龙·云 status badges, plus desktop filters and kanban."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.domain import (
    PRIORITIES,
    PRIORITY_COLORS,
    PRIORITY_LABELS,
    TASK_STATUS_COLORS,
    TASK_STATUS_LABELS,
    TASK_STATUSES,
)
from pmdesktop.services.errors import DomainError
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.dialogs.task_dialog import TaskDialog
from pmdesktop.ui.layout import polish_page
from pmdesktop.ui.theme import current_theme
from pmdesktop.ui.tokens import STATUS_BADGE
from pmdesktop.ui.widgets.badge_delegate import ROLE_PRIORITY, ROLE_PROGRESS, ROLE_STATUS, BadgeDelegate
from pmdesktop.util import today_local

COLUMNS = ["名称", "状态", "优先级", "开始", "结束", "进度", "里程碑", "附件"]


def _fmt_day(value: str | None) -> str:
    if not value:
        return ""
    try:
        day = date.fromisoformat(str(value)[:10])
    except ValueError:
        return str(value)
    return f"{day.month}月{day.day}日"


class TasksPage(QWidget):
    dataChanged = Signal()

    def __init__(self, services: WorkspaceServices, parent=None):
        super().__init__(parent)
        self.services = services
        self.workspace_id: int | None = None
        self._loading = False
        self._view_mode = "list"

        heading = QLabel("任务")
        heading.setObjectName("PageTitle")
        subtitle = QLabel("按项目查看层级任务，状态标签与应龙·云一致。")
        subtitle.setObjectName("PageSubtitle")

        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索任务")
        self.search.textChanged.connect(self._rebuild_tree)
        self.project_filter = QComboBox()
        self.project_filter.currentIndexChanged.connect(self._filter_changed)
        self.status_filter = QComboBox()
        self.status_filter.addItem("全部状态", None)
        for key in TASK_STATUSES:
            self.status_filter.addItem(TASK_STATUS_LABELS[key], key)
        self.status_filter.currentIndexChanged.connect(self._rebuild_tree)
        self.priority_filter = QComboBox()
        self.priority_filter.addItem("全部优先级", None)
        for key in PRIORITIES:
            self.priority_filter.addItem(PRIORITY_LABELS[key], key)
        self.priority_filter.currentIndexChanged.connect(self._rebuild_tree)

        create = QPushButton("新建任务")
        create.clicked.connect(self._create)
        self.list_btn = QPushButton("列表")
        self.list_btn.setObjectName("SegmentButton")
        self.list_btn.setCheckable(True)
        self.list_btn.setChecked(True)
        self.board_btn = QPushButton("看板")
        self.board_btn.setObjectName("SegmentButton")
        self.board_btn.setCheckable(True)
        self.list_btn.clicked.connect(lambda: self._set_mode("list"))
        self.board_btn.clicked.connect(lambda: self._set_mode("board"))
        segmented = QFrame()
        segmented.setObjectName("Segmented")
        segment_row = QHBoxLayout(segmented)
        segment_row.setContentsMargins(3, 3, 3, 3)
        segment_row.setSpacing(2)
        segment_row.addWidget(self.list_btn)
        segment_row.addWidget(self.board_btn)

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.search, 2)
        toolbar.addWidget(self.project_filter, 1)
        toolbar.addWidget(self.status_filter)
        toolbar.addWidget(self.priority_filter)
        toolbar.addWidget(segmented)
        toolbar.addWidget(create)

        self.model = QStandardItemModel(0, len(COLUMNS))
        self.model.setHorizontalHeaderLabels(COLUMNS)
        self.model.itemChanged.connect(self._on_item_changed)
        self.tree = QTreeView()
        self.tree.setObjectName("TaskTree")
        self.tree.setModel(self.model)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(False)
        self.tree.setRootIsDecorated(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.doubleClicked.connect(lambda *_: self._edit())
        self.tree.setColumnHidden(6, True)
        self.tree.setItemDelegate(BadgeDelegate(status_column=1, priority_column=2, progress_column=5, parent=self.tree))
        self.tree.setColumnWidth(1, 96)
        self.tree.setColumnWidth(2, 88)
        self.tree.setColumnWidth(5, 140)

        self.board_host = QWidget()
        self.board_layout = QHBoxLayout(self.board_host)
        self.board_layout.setContentsMargins(4, 4, 4, 8)
        self.board_layout.setSpacing(12)
        board_scroll = QScrollArea()
        board_scroll.setWidgetResizable(True)
        board_scroll.setWidget(self.board_host)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.tree)
        self.stack.addWidget(board_scroll)

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(subtitle)
        layout.addLayout(toolbar)
        layout.addWidget(self.stack, 1)
        polish_page(self)

    def reload(self, workspace_id: int | None, project_id: int | None = None) -> None:
        self.workspace_id = workspace_id
        current = project_id if project_id is not None else self.project_filter.currentData()
        self._loading = True
        self.project_filter.clear()
        self.project_filter.addItem("全部项目", None)
        if workspace_id is not None:
            for project in self.services.projects.list_active(workspace_id):
                self.project_filter.addItem(project["name"], project["id"])
        if current is not None:
            index = self.project_filter.findData(current)
            if index >= 0:
                self.project_filter.setCurrentIndex(index)
        self._loading = False
        self._rebuild_tree()

    def select_project(self, project_id: int | None) -> None:
        self.reload(self.workspace_id, project_id)

    def open_task(self, task_id: int) -> None:
        if self.workspace_id is None:
            return
        task = self.services.tasks.get(self.workspace_id, task_id)
        if task is None:
            return
        self.select_project(int(task["project_id"]))
        dialog = TaskDialog(
            services=self.services,
            workspace_id=self.workspace_id,
            project_id=int(task["project_id"]),
            task=task,
            parent=self,
        )
        dialog.exec()
        self.reload(self.workspace_id)
        self.dataChanged.emit()

    def _set_mode(self, mode: str) -> None:
        self._view_mode = mode
        self.list_btn.setChecked(mode == "list")
        self.board_btn.setChecked(mode == "board")
        self.stack.setCurrentIndex(0 if mode == "list" else 1)
        self._rebuild_tree()

    def _filter_changed(self) -> None:
        if not self._loading:
            self._rebuild_tree()

    def _matches(self, task: dict) -> bool:
        query = self.search.text().strip().lower()
        if query and query not in str(task.get("name") or "").lower():
            return False
        status = self.status_filter.currentData()
        if status and task.get("status") != status:
            return False
        priority = self.priority_filter.currentData()
        if priority and task.get("priority") != priority:
            return False
        return True

    def _rebuild_tree(self) -> None:
        self._loading = True
        self.model.removeRows(0, self.model.rowCount())
        if self.workspace_id is None:
            self._loading = False
            self._rebuild_board([])
            return
        project_id = self.project_filter.currentData()
        try:
            tasks = self.services.tasks.list(self.workspace_id, project_id)
            if project_id is None:
                active_ids = {
                    int(project["id"])
                    for project in self.services.projects.list_active(self.workspace_id)
                }
                tasks = [task for task in tasks if int(task["project_id"]) in active_ids]
        except DomainError:
            tasks = []
        visible = [task for task in tasks if self._matches(task) or self._has_matching_child(task, tasks)]
        by_parent: dict[int | None, list[dict]] = {}
        for task in visible:
            by_parent.setdefault(task.get("parent_id"), []).append(task)
        counts = self._attachment_counts(tasks)
        self._append_nodes(None, by_parent, counts, self.model.invisibleRootItem())
        self.tree.expandAll()
        self.tree.setColumnWidth(0, 260)
        self.tree.setColumnWidth(3, 150)
        self.tree.setColumnHidden(4, True)
        self._rebuild_board(tasks)
        self._loading = False

    def _has_matching_child(self, task: dict, tasks: list[dict]) -> bool:
        children = [row for row in tasks if row.get("parent_id") == task["id"]]
        return any(self._matches(child) or self._has_matching_child(child, tasks) for child in children)

    def _append_nodes(self, parent_id, by_parent, counts, parent_item) -> None:
        today = today_local().isoformat()
        for task in by_parent.get(parent_id, []):
            name = QStandardItem(task["name"])
            name.setData(int(task["id"]), Qt.ItemDataRole.UserRole)
            name.setEditable(True)
            name.setToolTip(task["name"])
            status_key = task.get("status") or "todo"
            label, fg, _bg = STATUS_BADGE.get(status_key, STATUS_BADGE["todo"])
            status = QStandardItem(label)
            status.setData(status_key, ROLE_STATUS)
            status.setEditable(False)
            priority_key = task.get("priority") or "normal"
            priority = QStandardItem(PRIORITY_LABELS.get(priority_key, priority_key))
            priority.setData(priority_key, ROLE_PRIORITY)
            priority.setEditable(False)
            start = QStandardItem(_fmt_day(task.get("start_date")))
            end_text = _fmt_day(task.get("end_date"))
            if task.get("start_date") and task.get("end_date"):
                span = QStandardItem(f"{_fmt_day(task.get('start_date'))} → {end_text}")
            else:
                span = start
            span.setEditable(False)
            overdue = bool(task.get("end_date") and str(task.get("end_date"))[:10] < today and status_key not in {"done", "cancelled"})
            if overdue:
                span.setForeground(QColor("#ff3b30"))
            progress_value = int(task.get("progress") or 0)
            progress = QStandardItem(f"{progress_value}%")
            progress.setData(progress_value, ROLE_PROGRESS)
            progress.setEditable(False)
            milestone = QStandardItem("◆" if task.get("is_milestone") else "")
            milestone.setEditable(False)
            attach_count = counts.get(int(task["id"]), 0)
            attach = QStandardItem(f"📎 {attach_count}" if attach_count else "")
            attach.setEditable(False)
            cells = [name, status, priority, span, QStandardItem(""), progress, milestone, attach]
            for item in cells:
                item.setData(int(task["id"]), Qt.ItemDataRole.UserRole)
            parent_item.appendRow(cells)
            self._append_nodes(int(task["id"]), by_parent, counts, name)

    def _rebuild_board(self, tasks: list[dict]) -> None:
        while self.board_layout.count():
            item = self.board_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        grouped = {key: [] for key in TASK_STATUSES}
        for task in tasks:
            if task.get("parent_id"):
                continue
            if self._matches(task):
                grouped.setdefault(task.get("status") or "todo", []).append(task)
        dark = current_theme() == "dark"
        for key in TASK_STATUSES:
            column = QFrame()
            column.setObjectName("KanbanColumn")
            col_layout = QVBoxLayout(column)
            col_layout.setContentsMargins(12, 12, 12, 12)
            col_layout.setSpacing(10)
            header = QHBoxLayout()
            header.setSpacing(8)
            dot = QLabel()
            dot.setFixedSize(8, 8)
            dot.setStyleSheet(
                f"background: {TASK_STATUS_COLORS.get(key, '#8e8e93')}; border-radius: 4px;"
            )
            title = QLabel(f"{TASK_STATUS_LABELS[key]} ({len(grouped.get(key, []))})")
            title.setObjectName("KanbanColumnTitle")
            header.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
            header.addWidget(title, 1)
            col_layout.addLayout(header)
            for task in grouped.get(key, []):
                card = QFrame()
                card.setObjectName("KanbanCard")
                card_layout = QVBoxLayout(card)
                card_layout.setContentsMargins(12, 10, 12, 10)
                card_layout.setSpacing(8)
                name = QLabel(task["name"])
                name.setObjectName("KanbanCardTitle")
                name.setWordWrap(True)
                priority_key = task.get("priority") or "normal"
                pill = QLabel(PRIORITY_LABELS.get(priority_key, priority_key))
                pill.setObjectName("PriorityPill")
                pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
                fg = PRIORITY_COLORS.get(priority_key, "#8e8e93")
                bg = {
                    "low": "rgba(142, 142, 147, 0.18)",
                    "normal": "rgba(0, 113, 227, 0.15)",
                    "high": "rgba(255, 149, 0, 0.20)",
                    "urgent": "rgba(255, 59, 48, 0.16)",
                }.get(priority_key, "rgba(142, 142, 147, 0.18)")
                pill.setStyleSheet(
                    f"color: {fg}; background: {bg}; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 600;"
                )
                start = _fmt_day(task.get("start_date"))
                end = _fmt_day(task.get("end_date"))
                if start and end and start != end:
                    date_text = f"{start} → {end}"
                else:
                    date_text = start or end or "未排期"
                dates = QLabel(date_text)
                dates.setObjectName("Muted")
                progress_value = max(0, min(100, int(task.get("progress") or 0)))
                progress_row = QHBoxLayout()
                progress_row.setSpacing(8)
                bar = QProgressBar()
                bar.setRange(0, 100)
                bar.setValue(progress_value)
                bar.setTextVisible(False)
                bar.setFixedHeight(6)
                percent = QLabel(f"{progress_value}%")
                percent.setObjectName("Muted")
                progress_row.addWidget(bar, 1)
                progress_row.addWidget(percent)
                meta = QHBoxLayout()
                meta.addWidget(pill, 0, Qt.AlignmentFlag.AlignLeft)
                meta.addStretch()
                card_layout.addWidget(name)
                card_layout.addLayout(meta)
                card_layout.addWidget(dates)
                card_layout.addLayout(progress_row)
                shadow = QGraphicsDropShadowEffect(card)
                shadow.setBlurRadius(14)
                shadow.setOffset(0, 2)
                shadow.setColor(QColor(16, 40, 52, 36 if not dark else 80))
                card.setGraphicsEffect(shadow)
                card.mousePressEvent = lambda _e, tid=int(task["id"]): self.open_task(tid)  # type: ignore[method-assign]
                col_layout.addWidget(card)
            col_layout.addStretch()
            self.board_layout.addWidget(column, 1)

    def _attachment_counts(self, tasks: list[dict]) -> dict[int, int]:
        if self.workspace_id is None:
            return {}
        counts: dict[int, int] = {}
        for task in tasks:
            counts[int(task["id"])] = self.services.attachments.count_for_entity(
                self.workspace_id, "task", int(task["id"])
            )
        return counts

    def selected_task_id(self) -> int | None:
        index = self.tree.currentIndex()
        if not index.isValid():
            return None
        item = self.model.itemFromIndex(index.siblingAtColumn(0))
        if item is None:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        return int(data) if data is not None else None

    def _menu(self, pos) -> None:
        menu = QMenu(self)
        menu.addAction("打开详情", self._edit)
        menu.addAction("添加子任务", self._add_subtask)
        menu.addAction("删除", self._delete)
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _require(self) -> tuple[int, int] | None:
        if self.workspace_id is None:
            QMessageBox.warning(self, "无法操作", "当前账号没有工作区")
            return None
        project_id = self.project_filter.currentData()
        if project_id is None:
            projects = self.services.projects.list_active(self.workspace_id)
            if not projects:
                QMessageBox.information(self, "任务", "请先创建项目")
                return None
            project_id = projects[0]["id"]
        return self.workspace_id, int(project_id)

    def _create(self) -> None:
        required = self._require()
        if required is None:
            return
        workspace_id, project_id = required
        dialog = TaskDialog(
            services=self.services,
            workspace_id=workspace_id,
            project_id=project_id,
            parent=self,
        )
        dialog.exec()
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _edit(self) -> None:
        if self.workspace_id is None:
            return
        task_id = self.selected_task_id()
        if task_id is None:
            return
        self.open_task(task_id)

    def _add_subtask(self) -> None:
        if self.workspace_id is None:
            return
        task_id = self.selected_task_id()
        if task_id is None:
            return
        task = self.services.tasks.get(self.workspace_id, task_id)
        if task is None:
            return
        dialog = TaskDialog(
            services=self.services,
            workspace_id=self.workspace_id,
            project_id=int(task["project_id"]),
            parent_id=task_id,
            parent=self,
        )
        dialog.exec()
        self.reload(self.workspace_id)
        self.dataChanged.emit()

    def _delete(self) -> None:
        if self.workspace_id is None:
            return
        task_id = self.selected_task_id()
        if task_id is None:
            return
        confirm = QMessageBox.question(self, "删除任务", "删除任务会同时删除其子任务和附件，确认？")
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            self.services.tasks.delete(self.workspace_id, task_id)
        except DomainError as exc:
            QMessageBox.warning(self, "无法删除任务", str(exc))
            return
        self.reload(self.workspace_id)
        self.dataChanged.emit()

    def _on_item_changed(self, item: QStandardItem) -> None:
        if self._loading or item.column() != 0 or self.workspace_id is None:
            return
        task_id = item.data(Qt.ItemDataRole.UserRole)
        if task_id is None:
            return
        try:
            self.services.tasks.rename(self.workspace_id, int(task_id), item.text())
        except DomainError as exc:
            QMessageBox.warning(self, "无法重命名", str(exc))
            self.reload(self.workspace_id)
            return
        self.dataChanged.emit()
