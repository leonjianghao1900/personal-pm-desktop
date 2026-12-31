"""Hierarchical task tree with project filter and inline rename."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.domain import PRIORITY_LABELS, TASK_STATUS_LABELS
from pmdesktop.services.errors import DomainError
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.dialogs.task_dialog import TaskDialog
from pmdesktop.ui.layout import polish_page

COLUMNS = ["名称", "状态", "优先级", "开始", "结束", "进度", "里程碑", "附件"]


class TasksPage(QWidget):
    dataChanged = Signal()

    def __init__(self, services: WorkspaceServices, parent=None):
        super().__init__(parent)
        self.services = services
        self.workspace_id: int | None = None
        self._loading = False

        heading = QLabel("任务")
        heading.setObjectName("PageTitle")
        self.project_filter = QComboBox()
        self.project_filter.currentIndexChanged.connect(self._filter_changed)

        create = QPushButton("新建任务")
        create.clicked.connect(self._create)
        edit = QPushButton("打开详情")
        edit.setObjectName("SecondaryButton")
        edit.clicked.connect(self._edit)
        subtask = QPushButton("添加子任务")
        subtask.setObjectName("SecondaryButton")
        subtask.clicked.connect(self._add_subtask)
        delete = QPushButton("删除")
        delete.setObjectName("SecondaryButton")
        delete.clicked.connect(self._delete)

        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("项目"))
        toolbar.addWidget(self.project_filter, 1)
        toolbar.addWidget(create)
        toolbar.addWidget(edit)
        toolbar.addWidget(subtask)
        toolbar.addWidget(delete)

        self.model = QStandardItemModel(0, len(COLUMNS))
        self.model.setHorizontalHeaderLabels(COLUMNS)
        self.model.itemChanged.connect(self._on_item_changed)
        self.tree = QTreeView()
        self.tree.setModel(self.model)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.doubleClicked.connect(lambda *_: self._edit())

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addLayout(toolbar)
        layout.addWidget(self.tree)
        polish_page(self)

    def reload(self, workspace_id: int | None, project_id: int | None = None) -> None:
        self.workspace_id = workspace_id
        current = project_id if project_id is not None else self.project_filter.currentData()
        self._loading = True
        self.project_filter.clear()
        self.project_filter.addItem("全部项目", None)
        if workspace_id is not None:
            for project in self.services.projects.list(workspace_id):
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

    def _filter_changed(self) -> None:
        if not self._loading:
            self._rebuild_tree()

    def _rebuild_tree(self) -> None:
        self._loading = True
        self.model.removeRows(0, self.model.rowCount())
        if self.workspace_id is None:
            self._loading = False
            return
        project_id = self.project_filter.currentData()
        try:
            tasks = self.services.tasks.list(self.workspace_id, project_id)
        except DomainError:
            tasks = []
        by_parent: dict[int | None, list[dict]] = {}
        for task in tasks:
            by_parent.setdefault(task.get("parent_id"), []).append(task)
        counts = self._attachment_counts(tasks)
        self._append_nodes(None, by_parent, counts, self.model.invisibleRootItem())
        self.tree.expandAll()
        for column in range(len(COLUMNS)):
            self.tree.resizeColumnToContents(column)
        self._loading = False

    def _append_nodes(self, parent_id, by_parent, counts, parent_item) -> None:
        for task in by_parent.get(parent_id, []):
            name = QStandardItem(task["name"])
            name.setData(int(task["id"]), Qt.ItemDataRole.UserRole)
            name.setEditable(True)
            cells = [name]
            values = [
                TASK_STATUS_LABELS.get(task.get("status"), task.get("status") or ""),
                PRIORITY_LABELS.get(task.get("priority"), task.get("priority") or ""),
                task.get("start_date") or "",
                task.get("end_date") or "",
                f"{int(task.get('progress') or 0)}%",
                "◆" if task.get("is_milestone") else "",
                str(counts.get(int(task["id"]), 0)),
            ]
            for value in values:
                item = QStandardItem(str(value))
                item.setEditable(False)
                item.setData(int(task["id"]), Qt.ItemDataRole.UserRole)
                cells.append(item)
            parent_item.appendRow(cells)
            self._append_nodes(int(task["id"]), by_parent, counts, name)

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

    def _require(self) -> tuple[int, int] | None:
        if self.workspace_id is None:
            QMessageBox.warning(self, "无法操作", "当前账号没有工作区")
            return None
        project_id = self.project_filter.currentData()
        if project_id is None:
            projects = self.services.projects.list(self.workspace_id)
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
