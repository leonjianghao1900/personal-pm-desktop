"""Inbox page with active/completed/archived tabs and promote-to-task."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.domain import INBOX_KIND_LABELS, INBOX_STATUS_LABELS, PRIORITY_LABELS
from pmdesktop.services.errors import DomainError
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.dialogs.inbox_dialog import InboxDialog
from pmdesktop.ui.dialogs.promote_dialog import PromoteDialog
from pmdesktop.ui.layout import polish_page


class InboxPage(QWidget):
    dataChanged = Signal()

    def __init__(self, services: WorkspaceServices, parent=None):
        super().__init__(parent)
        self.services = services
        self.workspace_id: int | None = None

        heading = QLabel("收件箱")
        heading.setObjectName("PageTitle")
        hint = QLabel("插队事项立刻记下，点子灵感随手收藏。")
        hint.setObjectName("Muted")

        self.quick = QLineEdit()
        self.quick.setPlaceholderText("快速添加标题，回车保存为点子")
        self.quick.returnPressed.connect(self._quick_add)
        add = QPushButton("添加")
        add.clicked.connect(self._create)
        quick_row = QHBoxLayout()
        quick_row.addWidget(self.quick, 1)
        quick_row.addWidget(add)

        self.tabs = QTabWidget()
        self.tables: dict[str, QTableWidget] = {}
        for status, label in INBOX_STATUS_LABELS.items():
            table = QTableWidget(0, 6)
            table.setHorizontalHeaderLabels(["类型", "标题", "优先级", "截止", "项目", "附件"])
            table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
            table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            table.doubleClicked.connect(lambda *_: self._edit())
            self.tables[status] = table
            self.tabs.addTab(table, label)

        edit = QPushButton("编辑")
        edit.setObjectName("SecondaryButton")
        edit.clicked.connect(self._edit)
        complete = QPushButton("完成")
        complete.setObjectName("SecondaryButton")
        complete.clicked.connect(self._complete)
        archive = QPushButton("归档")
        archive.setObjectName("SecondaryButton")
        archive.clicked.connect(self._archive)
        promote = QPushButton("转正为任务")
        promote.clicked.connect(self._promote)
        delete = QPushButton("删除")
        delete.setObjectName("SecondaryButton")
        delete.clicked.connect(self._delete)
        actions = QHBoxLayout()
        for button in (edit, complete, archive, promote, delete):
            actions.addWidget(button)
        actions.addStretch()

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(hint)
        layout.addLayout(quick_row)
        layout.addWidget(self.tabs)
        layout.addLayout(actions)
        polish_page(self)

    def reload(self, workspace_id: int | None) -> None:
        self.workspace_id = workspace_id
        for table in self.tables.values():
            table.setRowCount(0)
        if workspace_id is None:
            return
        projects = {row["id"]: row["name"] for row in self.services.projects.list(workspace_id)}
        grouped: dict[str, list[dict]] = {key: [] for key in self.tables}
        for item in self.services.inbox.list(workspace_id):
            grouped.setdefault(item.get("status") or "active", []).append(item)
        for status, table in self.tables.items():
            rows = grouped.get(status, [])
            table.setRowCount(len(rows))
            for index, row in enumerate(rows):
                count = self.services.attachments.count_for_entity(workspace_id, "inbox", int(row["id"]))
                values = [
                    INBOX_KIND_LABELS.get(row.get("kind"), row.get("kind") or ""),
                    row.get("title") or "",
                    PRIORITY_LABELS.get(row.get("priority"), row.get("priority") or ""),
                    (row.get("due_at") or "").replace("T", " ")[:16],
                    projects.get(row.get("project_id"), ""),
                    str(count),
                ]
                for column, value in enumerate(values):
                    cell = QTableWidgetItem(value)
                    cell.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
                    table.setItem(index, column, cell)
            tab_index = list(self.tables).index(status)
            self.tabs.setTabText(tab_index, f"{INBOX_STATUS_LABELS[status]} ({len(rows)})")

    def _current_table(self) -> QTableWidget:
        return self.tabs.currentWidget()  # type: ignore[return-value]

    def selected_item_id(self) -> int | None:
        table = self._current_table()
        row = table.currentRow()
        if row < 0:
            return None
        item = table.item(row, 0)
        return int(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _require_workspace(self) -> int | None:
        if self.workspace_id is None:
            QMessageBox.warning(self, "无法操作", "当前账号没有工作区")
            return None
        return self.workspace_id

    def _quick_add(self) -> None:
        workspace_id = self._require_workspace()
        title = self.quick.text().strip()
        if workspace_id is None or not title:
            return
        try:
            self.services.inbox.create(workspace_id, {"title": title, "kind": "idea"})
        except DomainError as exc:
            QMessageBox.warning(self, "无法添加", str(exc))
            return
        self.quick.clear()
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _create(self) -> None:
        workspace_id = self._require_workspace()
        if workspace_id is None:
            return
        dialog = InboxDialog(
            attachments=self.services.attachments,
            workspace_id=workspace_id,
            projects=self.services.projects.list_active(workspace_id),
            parent=self,
        )
        if dialog.exec() != InboxDialog.DialogCode.Accepted:
            return
        try:
            self.services.inbox.create(workspace_id, dialog.payload())
        except DomainError as exc:
            QMessageBox.warning(self, "无法添加", str(exc))
            return
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _edit(self) -> None:
        workspace_id = self._require_workspace()
        item_id = self.selected_item_id()
        if workspace_id is None or item_id is None:
            return
        item = self.services.inbox.get(workspace_id, item_id)
        if item is None:
            QMessageBox.warning(self, "无法编辑", "收件箱条目不存在")
            return
        dialog = InboxDialog(
            attachments=self.services.attachments,
            workspace_id=workspace_id,
            projects=self.services.projects.list_active(workspace_id),
            item=item,
            parent=self,
        )
        if dialog.exec() != InboxDialog.DialogCode.Accepted:
            return
        try:
            self.services.inbox.update(workspace_id, item_id, dialog.payload())
        except DomainError as exc:
            QMessageBox.warning(self, "无法保存", str(exc))
            return
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _complete(self) -> None:
        self._set_status("complete")

    def _archive(self) -> None:
        self._set_status("archive")

    def _set_status(self, action: str) -> None:
        workspace_id = self._require_workspace()
        item_id = self.selected_item_id()
        if workspace_id is None or item_id is None:
            return
        try:
            if action == "complete":
                self.services.inbox.complete(workspace_id, item_id)
            else:
                self.services.inbox.archive(workspace_id, item_id)
        except DomainError as exc:
            QMessageBox.warning(self, "无法更新", str(exc))
            return
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _promote(self) -> None:
        workspace_id = self._require_workspace()
        item_id = self.selected_item_id()
        if workspace_id is None or item_id is None:
            return
        item = self.services.inbox.get(workspace_id, item_id)
        if item is None:
            return
        projects = self.services.projects.list_active(workspace_id)
        if not projects:
            QMessageBox.information(self, "转正", "请先创建项目")
            return
        dialog = PromoteDialog(item, projects, parent=self)
        if dialog.exec() != PromoteDialog.DialogCode.Accepted:
            return
        project_id = dialog.project_id()
        if project_id is None:
            return
        try:
            self.services.inbox.promote(workspace_id, item_id, {"project_id": project_id})
        except DomainError as exc:
            QMessageBox.warning(self, "无法转正", str(exc))
            return
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _delete(self) -> None:
        workspace_id = self._require_workspace()
        item_id = self.selected_item_id()
        if workspace_id is None or item_id is None:
            return
        confirm = QMessageBox.question(self, "删除", "删除收件箱条目会同时删除附件，确认？")
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            self.services.inbox.delete(workspace_id, item_id)
        except DomainError as exc:
            QMessageBox.warning(self, "无法删除", str(exc))
            return
        self.reload(workspace_id)
        self.dataChanged.emit()
