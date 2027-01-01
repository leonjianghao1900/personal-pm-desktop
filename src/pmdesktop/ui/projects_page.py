"""Project list with create/edit/delete and task navigation."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.domain import PROJECT_STATUS_LABELS
from pmdesktop.services.errors import DomainError
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.dialogs.project_dialog import ProjectDialog
from pmdesktop.ui.export_excel import export_project_excel
from pmdesktop.ui.layout import polish_page


class ProjectsPage(QWidget):
    openTasks = Signal(int)
    openGantt = Signal(int)
    dataChanged = Signal()

    def __init__(self, services: WorkspaceServices, parent=None):
        super().__init__(parent)
        self.services = services
        self.workspace_id: int | None = None

        heading = QLabel("项目管理")
        heading.setObjectName("PageTitle")
        create = QPushButton("新建项目")
        create.clicked.connect(self._create)
        edit = QPushButton("编辑")
        edit.setObjectName("SecondaryButton")
        edit.clicked.connect(self._edit)
        delete = QPushButton("删除")
        delete.setObjectName("SecondaryButton")
        delete.clicked.connect(self._delete)
        open_tasks = QPushButton("打开任务")
        open_tasks.setObjectName("SecondaryButton")
        open_tasks.clicked.connect(self._open_tasks)
        gantt = QPushButton("甘特图")
        gantt.setObjectName("SecondaryButton")
        gantt.clicked.connect(self._open_gantt)
        export_btn = QPushButton("导出 Excel")
        export_btn.setObjectName("SecondaryButton")
        export_btn.clicked.connect(self._export_excel)
        archive = QPushButton("归档")
        archive.setObjectName("SecondaryButton")
        archive.clicked.connect(self._archive)

        toolbar = QHBoxLayout()
        toolbar.addWidget(create)
        toolbar.addWidget(edit)
        toolbar.addWidget(archive)
        toolbar.addWidget(delete)
        toolbar.addWidget(open_tasks)
        toolbar.addWidget(gantt)
        toolbar.addWidget(export_btn)
        toolbar.addStretch()

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["颜色", "名称", "开始", "结束", "状态", "任务数"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(lambda *_: self._edit())

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addLayout(toolbar)
        layout.addWidget(self.table)
        polish_page(self)

    def reload(self, workspace_id: int | None) -> None:
        self.workspace_id = workspace_id
        self.table.setRowCount(0)
        if workspace_id is None:
            return
        rows = self.services.projects.list_active(workspace_id)
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            color_item = QTableWidgetItem("")
            color_item.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
            color_item.setBackground(_qcolor(row.get("color") or "#0071e3"))
            values = [
                color_item,
                QTableWidgetItem(row["name"]),
                QTableWidgetItem(row.get("start_date") or ""),
                QTableWidgetItem(row.get("end_date") or ""),
                QTableWidgetItem(PROJECT_STATUS_LABELS.get(row.get("status"), row.get("status") or "")),
                QTableWidgetItem(str(row.get("task_count") or 0)),
            ]
            for column, item in enumerate(values):
                if column:
                    item.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
                self.table.setItem(index, column, item)

    def selected_project_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return int(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _require_workspace(self) -> int | None:
        if self.workspace_id is None:
            QMessageBox.warning(self, "无法操作", "当前账号没有工作区")
            return None
        return self.workspace_id

    def _create(self) -> None:
        workspace_id = self._require_workspace()
        if workspace_id is None:
            return
        dialog = ProjectDialog(parent=self)
        if dialog.exec() != ProjectDialog.DialogCode.Accepted:
            return
        try:
            self.services.projects.create(workspace_id, dialog.payload())
        except DomainError as exc:
            QMessageBox.warning(self, "无法创建项目", str(exc))
            return
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _edit(self) -> None:
        workspace_id = self._require_workspace()
        project_id = self.selected_project_id()
        if workspace_id is None or project_id is None:
            return
        project = self.services.projects.get(workspace_id, project_id)
        if project is None:
            QMessageBox.warning(self, "无法编辑", "项目不存在")
            return
        dialog = ProjectDialog(project, parent=self)
        if dialog.exec() != ProjectDialog.DialogCode.Accepted:
            return
        if dialog.archive_requested:
            self._archive_project(workspace_id, project_id)
            return
        try:
            self.services.projects.update(workspace_id, project_id, dialog.payload())
        except DomainError as exc:
            QMessageBox.warning(self, "无法保存项目", str(exc))
            return
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _archive(self) -> None:
        workspace_id = self._require_workspace()
        project_id = self.selected_project_id()
        if workspace_id is None or project_id is None:
            return
        self._archive_project(workspace_id, project_id)

    def _archive_project(self, workspace_id: int, project_id: int) -> None:
        from pmdesktop.ui.archive_page import confirm_archive

        project = self.services.projects.get(workspace_id, project_id)
        if project is None:
            QMessageBox.warning(self, "无法归档", "项目不存在")
            return
        if not confirm_archive(self, project["name"]):
            return
        try:
            self.services.projects.archive(workspace_id, project_id)
        except DomainError as exc:
            QMessageBox.warning(self, "无法归档", str(exc))
            return
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _delete(self) -> None:
        workspace_id = self._require_workspace()
        project_id = self.selected_project_id()
        if workspace_id is None or project_id is None:
            return
        project = self.services.projects.get(workspace_id, project_id)
        if project is not None and project.get("status") == "archived":
            QMessageBox.warning(self, "无法删除项目", "项目已归档，请先恢复再删除")
            return
        confirm = QMessageBox.question(
            self, "删除项目", "删除项目会级联删除任务、依赖、费用和附件，确认？"
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            self.services.projects.delete(workspace_id, project_id)
        except DomainError as exc:
            QMessageBox.warning(self, "无法删除项目", str(exc))
            return
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _open_tasks(self) -> None:
        project_id = self.selected_project_id()
        if project_id is not None:
            self.openTasks.emit(project_id)

    def _open_gantt(self) -> None:
        project_id = self.selected_project_id()
        if project_id is not None:
            self.openGantt.emit(project_id)

    def _export_excel(self) -> None:
        export_project_excel(self, self.services, self.workspace_id, self.selected_project_id())


def _qcolor(value: str):
    from PySide6.QtGui import QColor

    return QColor(value)
