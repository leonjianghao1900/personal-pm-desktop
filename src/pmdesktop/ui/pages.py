from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.backup.errors import BackupError
from pmdesktop.backup.service import BackupService
from pmdesktop.repository.business import (
    CostRepository,
    InboxRepository,
    ProjectRepository,
    TaskRepository,
)
from pmdesktop.repository.users import UserRepository
from pmdesktop.repository.workspaces import WorkspaceRepository
from pmdesktop.services.auth import AuthError, AuthService, Session


class PlaceholderPage(QWidget):
    def __init__(self, title: str, detail: str, parent=None):
        super().__init__(parent)
        heading = QLabel(title)
        heading.setStyleSheet("font-size: 20px; font-weight: 600;")
        body = QLabel(detail)
        body.setWordWrap(True)
        body.setObjectName("Muted")
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(body)
        layout.addStretch()


class DashboardPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        heading = QLabel("总览")
        heading.setStyleSheet("font-size: 20px; font-weight: 600;")
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(self.summary)
        layout.addStretch()

    def reload(self, db, workspace_id: int | None) -> None:
        if workspace_id is None:
            self.summary.setText("当前账号尚未分配工作区。")
            return
        projects = ProjectRepository(db).count(workspace_id)
        tasks = TaskRepository(db).count(workspace_id)
        costs = CostRepository(db).count(workspace_id)
        inbox = InboxRepository(db).count(workspace_id)
        self.summary.setText(
            f"当前工作区共有 {projects} 个项目、{tasks} 个任务、{costs} 条费用、{inbox} 条收件箱事项。"
        )


class UnassignedPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        heading = QLabel("尚未分配工作区")
        heading.setStyleSheet("font-size: 20px; font-weight: 600;")
        body = QLabel("请联系管理员将你分配到一个工作区。在此之前无法查看项目数据。")
        body.setWordWrap(True)
        body.setObjectName("Muted")
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(body)
        layout.addStretch()


class SettingsPage(QWidget):
    def __init__(self, backup: BackupService, parent=None):
        super().__init__(parent)
        self.backup = backup
        self.workspace_id: int | None = None
        heading = QLabel("设置 · 备份 / 恢复")
        heading.setStyleSheet("font-size: 20px; font-weight: 600;")
        hint = QLabel(
            "单工作区 JSON / ZIP 可与 personal-pm-web 双向导入。"
            "Full-instance 备份仅用于桌面端之间迁移，不含密码哈希。"
        )
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        self.status = QLabel("")
        self.status.setWordWrap(True)

        export_json = QPushButton("导出当前工作区 JSON")
        export_zip = QPushButton("导出当前工作区 ZIP")
        import_current = QPushButton("导入到当前工作区")
        import_new = QPushButton("导入到新工作区")
        export_full = QPushButton("导出 Full-instance")
        import_full = QPushButton("恢复 Full-instance")
        for button in (export_json, export_zip, import_current, import_new, export_full, import_full):
            button.setObjectName("SecondaryButton")
        export_json.clicked.connect(self._export_json)
        export_zip.clicked.connect(self._export_zip)
        import_current.clicked.connect(self._import_current)
        import_new.clicked.connect(self._import_new)
        export_full.clicked.connect(self._export_full)
        import_full.clicked.connect(self._import_full)

        row1 = QHBoxLayout()
        row1.addWidget(export_json)
        row1.addWidget(export_zip)
        row2 = QHBoxLayout()
        row2.addWidget(import_current)
        row2.addWidget(import_new)
        row3 = QHBoxLayout()
        row3.addWidget(export_full)
        row3.addWidget(import_full)

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(hint)
        layout.addLayout(row1)
        layout.addLayout(row2)
        layout.addLayout(row3)
        layout.addWidget(self.status)
        layout.addStretch()

    def set_workspace(self, workspace_id: int | None) -> None:
        self.workspace_id = workspace_id

    def _require_workspace(self) -> int | None:
        if self.workspace_id is None:
            QMessageBox.warning(self, "无法操作", "当前账号没有工作区")
            return None
        return self.workspace_id

    def _export_json(self) -> None:
        workspace_id = self._require_workspace()
        if workspace_id is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出 JSON", "pm-backup.json", "JSON (*.json)")
        if not path:
            return
        result = self.backup.export_json(workspace_id, Path(path))
        self.status.setText(f"已导出 {result.path}")

    def _export_zip(self) -> None:
        workspace_id = self._require_workspace()
        if workspace_id is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出 ZIP", "pm-backup.zip", "ZIP (*.zip)")
        if not path:
            return
        result = self.backup.export_zip(workspace_id, Path(path))
        extra = "；".join(result.warnings)
        self.status.setText(f"已导出 {result.path}" + (f"。{extra}" if extra else ""))

    def _pick_backup(self) -> Path | None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择备份", "", "Backup (*.json *.zip)"
        )
        return Path(path) if path else None

    def _import_current(self) -> None:
        workspace_id = self._require_workspace()
        if workspace_id is None:
            return
        source = self._pick_backup()
        if source is None:
            return
        try:
            result = self.backup.import_into_workspace(workspace_id, source)
        except BackupError as exc:
            QMessageBox.warning(self, "导入失败", str(exc))
            return
        rollback = f"，回滚备份：{result.rollback_path}" if result.rollback_path else ""
        self.status.setText(f"已恢复到当前工作区{rollback}")

    def _import_new(self) -> None:
        source = self._pick_backup()
        if source is None:
            return
        try:
            result = self.backup.import_into_new_workspace(source)
        except BackupError as exc:
            QMessageBox.warning(self, "导入失败", str(exc))
            return
        self.status.setText(f"已导入到新工作区 #{result.workspace_id}")

    def _export_full(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 Full-instance", "pm-full-instance.zip", "ZIP (*.zip)"
        )
        if not path:
            return
        result = self.backup.export_full_instance(Path(path))
        self.status.setText(f"已导出 {result.path}")

    def _import_full(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择 Full-instance", "", "ZIP (*.zip)")
        if not path:
            return
        confirm = QMessageBox.question(
            self,
            "确认恢复",
            "Full-instance 恢复会替换本机全部工作区和用户，且需要重新设置密码。继续？",
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            result = self.backup.import_full_instance(Path(path))
        except BackupError as exc:
            QMessageBox.warning(self, "恢复失败", str(exc))
            return
        self.status.setText(
            f"已恢复 {result['workspaces']} 个工作区、{result['users']} 个用户。请重新登录并设置密码。"
        )


class UsersPage(QWidget):
    def __init__(self, auth: AuthService, users: UserRepository, workspaces: WorkspaceRepository, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.users = users
        self.workspaces = workspaces
        heading = QLabel("用户")
        heading.setStyleSheet("font-size: 20px; font-weight: 600;")
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["ID", "邮箱", "显示名", "角色", "工作区"])
        self.email = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.display_name = QLineEdit()
        self.role = QComboBox()
        self.role.addItems(["user", "admin"])
        self.workspace = QComboBox()
        create = QPushButton("创建用户")
        create.clicked.connect(self._create)
        delete = QPushButton("删除所选用户")
        delete.setObjectName("SecondaryButton")
        delete.clicked.connect(self._delete)
        form = QFormLayout()
        form.addRow("邮箱", self.email)
        form.addRow("密码", self.password)
        form.addRow("显示名", self.display_name)
        form.addRow("角色", self.role)
        form.addRow("工作区", self.workspace)
        buttons = QHBoxLayout()
        buttons.addWidget(create)
        buttons.addWidget(delete)
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(self.table)
        layout.addLayout(form)
        layout.addLayout(buttons)

    def reload(self) -> None:
        self.workspace.clear()
        self.workspace.addItem("（无）", None)
        for row in self.workspaces.list_all():
            self.workspace.addItem(row["name"], row["id"])
        records = self.users.list_all()
        self.table.setRowCount(len(records))
        for index, row in enumerate(records):
            values = [
                str(row["id"]),
                row["email"],
                row["display_name"],
                row["role"],
                row.get("workspace_name") or "",
            ]
            for column, value in enumerate(values):
                self.table.setItem(index, column, QTableWidgetItem(value))

    def _create(self) -> None:
        session = self.auth.session
        if session is None:
            return
        try:
            self.auth.create_user_record(
                actor=session,
                email=self.email.text(),
                password=self.password.text(),
                display_name=self.display_name.text(),
                role=self.role.currentText(),
                workspace_id=self.workspace.currentData(),
            )
        except AuthError as exc:
            QMessageBox.warning(self, "无法创建用户", str(exc))
            return
        self.reload()

    def _delete(self) -> None:
        session = self.auth.session
        row = self.table.currentRow()
        if session is None or row < 0:
            return
        user_id = int(self.table.item(row, 0).text())
        try:
            self.auth.delete_user(session, user_id)
        except AuthError as exc:
            QMessageBox.warning(self, "无法删除用户", str(exc))
            return
        self.reload()


class WorkspacesPage(QWidget):
    def __init__(self, auth: AuthService, workspaces: WorkspaceRepository, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.workspaces = workspaces
        heading = QLabel("工作区")
        heading.setStyleSheet("font-size: 20px; font-weight: 600;")
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["ID", "名称", "成员数"])
        self.name = QLineEdit()
        create = QPushButton("创建工作区")
        create.clicked.connect(self._create)
        delete = QPushButton("删除所选工作区")
        delete.setObjectName("SecondaryButton")
        delete.clicked.connect(self._delete)
        form = QFormLayout()
        form.addRow("名称", self.name)
        buttons = QHBoxLayout()
        buttons.addWidget(create)
        buttons.addWidget(delete)
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(self.table)
        layout.addLayout(form)
        layout.addLayout(buttons)

    def reload(self) -> None:
        records = self.workspaces.list_all()
        self.table.setRowCount(len(records))
        for index, row in enumerate(records):
            self.table.setItem(index, 0, QTableWidgetItem(str(row["id"])))
            self.table.setItem(index, 1, QTableWidgetItem(row["name"]))
            self.table.setItem(index, 2, QTableWidgetItem(str(row["member_count"])))

    def _create(self) -> None:
        session = self.auth.session
        if session is None:
            return
        try:
            self.auth.create_workspace(session, self.name.text())
        except (AuthError, ValueError) as exc:
            QMessageBox.warning(self, "无法创建工作区", str(exc))
            return
        self.name.clear()
        self.reload()

    def _delete(self) -> None:
        session = self.auth.session
        row = self.table.currentRow()
        if session is None or row < 0:
            return
        workspace_id = int(self.table.item(row, 0).text())
        try:
            self.auth.delete_workspace(session, workspace_id)
        except (AuthError, ValueError) as exc:
            QMessageBox.warning(self, "无法删除工作区", str(exc))
            return
        self.reload()
