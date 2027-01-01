"""Archived project list and read-only project view."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.domain import PROJECT_STATUS_LABELS, TASK_STATUS_LABELS
from pmdesktop.services.errors import DomainError
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.export_excel import export_project_excel
from pmdesktop.ui.gantt_page import GanttPage
from pmdesktop.ui.layout import polish_dialog, polish_page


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


class ArchivePage(QWidget):
    dataChanged = Signal()

    def __init__(self, services: WorkspaceServices, parent=None):
        super().__init__(parent)
        self.services = services
        self.workspace_id: int | None = None
        self.project_id: int | None = None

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
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索已归档项目")
        self.search.textChanged.connect(self._fill_list)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["名称", "开始", "结束", "任务数"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(lambda *_: self._open_selected())
        open_btn = QPushButton("打开")
        open_btn.clicked.connect(self._open_selected)
        restore = QPushButton("恢复")
        restore.setObjectName("SecondaryButton")
        restore.clicked.connect(self._restore_selected)
        toolbar = QHBoxLayout()
        toolbar.addWidget(self.search, 1)
        toolbar.addWidget(open_btn)
        toolbar.addWidget(restore)
        layout = QVBoxLayout(page)
        layout.addWidget(heading)
        layout.addLayout(toolbar)
        layout.addWidget(self.table)
        polish_page(page)
        return page

    def _build_detail(self) -> QWidget:
        page = QWidget()
        back = QPushButton("返回归档列表")
        back.setObjectName("SecondaryButton")
        back.clicked.connect(self._show_list)
        self.detail_title = QLabel("已归档项目")
        self.detail_title.setObjectName("PageTitle")
        self.readonly_hint = QLabel("只读查看。恢复后才能修改任务、费用和附件。")
        self.readonly_hint.setObjectName("Muted")
        export_btn = QPushButton("导出 Excel")
        export_btn.setObjectName("SecondaryButton")
        export_btn.clicked.connect(self._export)
        restore = QPushButton("恢复")
        restore.clicked.connect(self._restore_current)
        delete = QPushButton("删除")
        delete.setObjectName("SecondaryButton")
        delete.setEnabled(False)
        delete.setToolTip("项目已归档，请先恢复再删除")
        header = QHBoxLayout()
        header.addWidget(back)
        header.addWidget(self.detail_title, 1)
        header.addWidget(export_btn)
        header.addWidget(delete)
        header.addWidget(restore)

        self.tabs = QTabWidget()
        self.task_table = self._table(["名称", "状态", "开始", "结束", "进度"])
        self.gantt = GanttPage(self.services, read_only=True)
        self.cost_table = self._table(["名称", "类别", "日期", "金额"])
        self.attachment_table = self._table(["文件", "所属", "大小"])
        self.tabs.addTab(self.task_table, "任务")
        self.tabs.addTab(self.gantt, "甘特图")
        self.tabs.addTab(self.cost_table, "费用")
        self.tabs.addTab(self.attachment_table, "附件")

        layout = QVBoxLayout(page)
        layout.addLayout(header)
        layout.addWidget(self.readonly_hint)
        layout.addWidget(self.tabs, 1)
        polish_page(page)
        return page

    def _table(self, headers: list[str]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        return table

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
        self.table.setRowCount(0)
        if self.workspace_id is None:
            return
        query = self.search.text().strip().lower()
        rows = [
            row
            for row in self.services.projects.list_archived(self.workspace_id)
            if not query or query in str(row.get("name") or "").lower()
        ]
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = [
                row["name"],
                row.get("start_date") or "",
                row.get("end_date") or "",
                str(row.get("task_count") or 0),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
                self.table.setItem(index, column, item)

    def _selected_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return int(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _open_selected(self) -> None:
        project_id = self._selected_id()
        if project_id is not None:
            self._show_detail(project_id)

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
        status = PROJECT_STATUS_LABELS.get(project.get("status"), "已归档")
        self.detail_title.setText(f"{project['name']} · {status}")
        self._fill_tasks(project_id)
        self.gantt.reload(self.workspace_id, project_id)
        self._fill_costs(project_id)
        self._fill_attachments(project_id)
        self.stack.setCurrentIndex(1)

    def _fill_tasks(self, project_id: int) -> None:
        tasks = self.services.tasks.list(self.workspace_id, project_id)
        self.task_table.setRowCount(len(tasks))
        for index, task in enumerate(tasks):
            values = [
                task["name"],
                TASK_STATUS_LABELS.get(task.get("status"), task.get("status") or ""),
                task.get("start_date") or "",
                task.get("end_date") or "",
                f"{int(task.get('progress') or 0)}%",
            ]
            for column, value in enumerate(values):
                self.task_table.setItem(index, column, QTableWidgetItem(value))

    def _fill_costs(self, project_id: int) -> None:
        costs = self.services.costs.list(self.workspace_id, project_id)
        self.cost_table.setRowCount(len(costs))
        for index, cost in enumerate(costs):
            values = [
                cost.get("name") or "",
                cost.get("category") or "",
                cost.get("spent_at") or "",
                f"¥{float(cost.get('amount') or 0):.2f}",
            ]
            for column, value in enumerate(values):
                self.cost_table.setItem(index, column, QTableWidgetItem(value))

    def _fill_attachments(self, project_id: int) -> None:
        rows = []
        for task in self.services.tasks.list(self.workspace_id, project_id):
            for item in self.services.attachments.list_for_entity(self.workspace_id, "task", int(task["id"])):
                rows.append((item, f"任务 · {task['name']}"))
        for cost in self.services.costs.list(self.workspace_id, project_id):
            for item in self.services.attachments.list_for_entity(self.workspace_id, "cost", int(cost["id"])):
                rows.append((item, f"费用 · {cost.get('name') or ''}"))
        self.attachment_table.setRowCount(len(rows))
        for index, (item, owner) in enumerate(rows):
            values = [item.get("original_name") or "", owner, str(item.get("size") or 0)]
            for column, value in enumerate(values):
                self.attachment_table.setItem(index, column, QTableWidgetItem(value))

    def _export(self) -> None:
        export_project_excel(self, self.services, self.workspace_id, self.project_id)

    def _restore_selected(self) -> None:
        project_id = self._selected_id()
        if project_id is not None:
            self._restore(project_id)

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
