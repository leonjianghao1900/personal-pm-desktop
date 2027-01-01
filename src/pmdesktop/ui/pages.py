from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.backup.errors import BackupError
from pmdesktop.backup.service import BackupService
from pmdesktop.branding import (
    APP_DISPLAY_NAME_MIXED,
    WEB_EDITION_NAME,
    WEB_EDITION_URL,
    about_version_text,
    logo_label,
)
from pmdesktop.domain import PRESET_COLORS
from pmdesktop.platform.paths import AppPaths
from pmdesktop.repository.users import UserRepository
from pmdesktop.repository.workspaces import WorkspaceRepository
from pmdesktop.services.auth import AuthError, AuthService
from pmdesktop.services.errors import DomainError
from pmdesktop.services.idle_lock import ALLOWED_IDLE_MINUTES, normalize_idle_minutes
from pmdesktop.services.updates import UpdateCheckError, check_latest_release
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.dialogs.password_dialog import ChangePasswordDialog
from pmdesktop.ui.dialogs.restore_admin_dialog import RestoreAdminPasswordDialog
from pmdesktop.ui.dialogs.user_dialogs import CreateUserDialog, EditUserDialog, ResetPasswordDialog
from pmdesktop.ui.layout import polish_page


class PlaceholderPage(QWidget):
    def __init__(self, title: str, detail: str, parent=None):
        super().__init__(parent)
        heading = QLabel(title)
        heading.setObjectName("PageTitle")
        body = QLabel(detail)
        body.setWordWrap(True)
        body.setObjectName("Muted")
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(body)
        layout.addStretch()
        polish_page(self)


class UnassignedPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        heading = QLabel("等待分配工作区")
        heading.setObjectName("PageTitle")
        body = QLabel("请联系管理员将你分配到一个工作区。在此之前无法查看项目数据。")
        body.setWordWrap(True)
        body.setObjectName("Muted")
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(body)
        layout.addStretch()
        polish_page(self)


class SettingsPage(QWidget):
    idleTimeoutChanged = Signal(int)
    nativeChromeChanged = Signal(bool)
    passwordChanged = Signal()

    def __init__(
        self,
        backup: BackupService,
        *,
        auth: AuthService | None = None,
        paths: AppPaths | None = None,
        services: WorkspaceServices | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.backup = backup
        self.auth = auth
        self.paths = paths
        self.services = services
        self.workspace_id: int | None = None
        self.on_data_changed = None
        heading = QLabel("设置")
        heading.setObjectName("PageTitle")

        about_title = QLabel("关于")
        about_title.setObjectName("SectionTitle")
        about_row = QHBoxLayout()
        about_row.addWidget(logo_label(64, "AboutLogo"))
        about_text = QVBoxLayout()
        about_name = QLabel(APP_DISPLAY_NAME_MIXED)
        about_name.setObjectName("AboutTitle")
        about_name.setObjectName("AboutTitle")
        about_version = QLabel(about_version_text())
        about_version.setObjectName("AboutVersion")
        about_contract = QLabel(
            f"与 Web 版 {WEB_EDITION_NAME} 共享统一数据契约，备份可双向导入导出。\n{WEB_EDITION_URL}"
        )
        about_contract.setObjectName("AboutContract")
        about_contract.setWordWrap(True)
        about_text.addWidget(about_name)
        about_text.addWidget(about_version)
        about_text.addWidget(about_contract)
        about_row.addLayout(about_text, 1)

        password_title = QLabel("修改密码")
        password_title.setObjectName("SectionTitle")
        change_password = QPushButton("修改密码")
        change_password.clicked.connect(self._change_password)

        lock_title = QLabel("空闲自动锁屏")
        lock_title.setObjectName("SectionTitle")
        self.idle_combo = QComboBox()
        labels = {0: "关闭", 5: "5 分钟", 15: "15 分钟", 30: "30 分钟"}
        for minutes in ALLOWED_IDLE_MINUTES:
            self.idle_combo.addItem(labels[minutes], minutes)
        self.idle_combo.currentIndexChanged.connect(self._idle_changed)

        chrome_title = QLabel("窗口效果")
        chrome_title.setObjectName("SectionTitle")
        self.native_chrome_check = QCheckBox("关闭原生毛玻璃 / Mica，改用纯色背景")
        self.native_chrome_check.toggled.connect(self._native_chrome_changed)
        chrome_hint = QLabel("也可设置环境变量 YINGLONG_NO_VIBRANCY=1。原生效果初始化失败时会自动回退到纯色。")
        chrome_hint.setObjectName("Muted")
        chrome_hint.setWordWrap(True)

        update_title = QLabel("更新")
        update_title.setObjectName("SectionTitle")
        update_hint = QLabel("默认完全离线。只有点击下方按钮时才会访问 GitHub Releases。")
        update_hint.setObjectName("Muted")
        update_hint.setWordWrap(True)
        check_update = QPushButton("手动检查更新")
        check_update.setObjectName("SecondaryButton")
        check_update.clicked.connect(self._check_update)
        self.update_status = QLabel("")
        self.update_status.setWordWrap(True)

        category_title = QLabel("费用分类")
        category_title.setObjectName("SectionTitle")
        self.category_table = QTableWidget(0, 3)
        self.category_table.setHorizontalHeaderLabels(["名称", "颜色", "内置"])
        self.category_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        add_cat = QPushButton("新建类别")
        add_cat.clicked.connect(self._create_category)
        rename_cat = QPushButton("重命名")
        rename_cat.setObjectName("SecondaryButton")
        rename_cat.clicked.connect(self._rename_category)
        recolor_cat = QPushButton("更换颜色")
        recolor_cat.setObjectName("SecondaryButton")
        recolor_cat.clicked.connect(self._recolor_category)
        delete_cat = QPushButton("删除类别")
        delete_cat.setObjectName("SecondaryButton")
        delete_cat.clicked.connect(self._delete_category)
        cat_buttons = QHBoxLayout()
        for button in (add_cat, rename_cat, recolor_cat, delete_cat):
            cat_buttons.addWidget(button)
        cat_buttons.addStretch()

        backup_title = QLabel("备份 / 恢复")
        backup_title.setObjectName("SectionTitle")
        hint = QLabel(
            f"单工作区 JSON / ZIP 可与 {WEB_EDITION_NAME} 双向导入。"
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
        self.import_new_button = import_new
        self.export_full_button = export_full
        self.import_full_button = import_full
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

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.addWidget(heading)
        layout.addWidget(about_title)
        layout.addLayout(about_row)
        layout.addWidget(password_title)
        layout.addWidget(change_password)
        layout.addWidget(lock_title)
        layout.addWidget(self.idle_combo)
        layout.addWidget(chrome_title)
        layout.addWidget(self.native_chrome_check)
        layout.addWidget(chrome_hint)
        layout.addWidget(update_title)
        layout.addWidget(update_hint)
        layout.addWidget(check_update)
        layout.addWidget(self.update_status)
        layout.addWidget(category_title)
        layout.addWidget(self.category_table)
        layout.addLayout(cat_buttons)
        layout.addWidget(backup_title)
        layout.addWidget(hint)
        layout.addLayout(row1)
        layout.addLayout(row2)
        layout.addLayout(row3)
        layout.addWidget(self.status)
        layout.addStretch()
        polish_page(body)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self._load_idle_setting()
        self._load_native_chrome_setting()
        self._refresh_admin_backup_controls()

    def set_workspace(self, workspace_id: int | None) -> None:
        self.workspace_id = workspace_id
        self._reload_categories()
        self._refresh_admin_backup_controls()

    def _is_admin(self) -> bool:
        session = self.auth.session if self.auth is not None else None
        return bool(session and session.is_admin)

    def _refresh_admin_backup_controls(self) -> None:
        visible = self._is_admin()
        for button in (self.import_new_button, self.export_full_button, self.import_full_button):
            button.setVisible(visible)
            button.setEnabled(visible)

    def _load_idle_setting(self) -> None:
        minutes = 0
        if self.paths is not None:
            minutes = normalize_idle_minutes(self.paths.load_config().get("idle_lock_minutes"))
        index = self.idle_combo.findData(minutes)
        self.idle_combo.blockSignals(True)
        if index >= 0:
            self.idle_combo.setCurrentIndex(index)
        self.idle_combo.blockSignals(False)

    def _idle_changed(self) -> None:
        minutes = normalize_idle_minutes(self.idle_combo.currentData())
        if self.paths is not None:
            self.paths.save_config({"idle_lock_minutes": minutes})
        self.idleTimeoutChanged.emit(minutes)

    def _load_native_chrome_setting(self) -> None:
        disabled = False
        if self.paths is not None:
            disabled = bool(self.paths.load_config().get("disable_native_chrome"))
        self.native_chrome_check.blockSignals(True)
        self.native_chrome_check.setChecked(disabled)
        self.native_chrome_check.blockSignals(False)

    def _native_chrome_changed(self, disabled: bool) -> None:
        if self.paths is not None:
            self.paths.save_config({"disable_native_chrome": bool(disabled)})
        self.nativeChromeChanged.emit(bool(disabled))

    def _change_password(self) -> None:
        if self.auth is None:
            return
        dialog = ChangePasswordDialog(self.auth, parent=self)
        if dialog.exec() == ChangePasswordDialog.DialogCode.Accepted:
            self.status.setText("密码已更新")
            self.passwordChanged.emit()

    def _check_update(self) -> None:
        try:
            result = check_latest_release()
        except UpdateCheckError as exc:
            self.update_status.setText(str(exc))
            return
        latest = result.get("latest_version") or "未知"
        if result.get("has_update"):
            self.update_status.setText(f"发现新版本 {latest}（当前 {result['current_version']}）")
        else:
            self.update_status.setText(f"当前已是最新版本（{result['current_version']} / 最新 {latest}）")

    def _reload_categories(self) -> None:
        self.category_table.setRowCount(0)
        if self.workspace_id is None or self.services is None:
            return
        rows = self.services.categories.list(self.workspace_id)
        self.category_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            name_item = QTableWidgetItem(row["name"])
            name_item.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
            color_item = QTableWidgetItem(row.get("color") or "")
            color_item.setBackground(QColor(row.get("color") or "#8e8e93"))
            builtin = QTableWidgetItem("是" if row.get("is_builtin") else "")
            self.category_table.setItem(index, 0, name_item)
            self.category_table.setItem(index, 1, color_item)
            self.category_table.setItem(index, 2, builtin)

    def _selected_category_id(self) -> int | None:
        row = self.category_table.currentRow()
        if row < 0:
            return None
        item = self.category_table.item(row, 0)
        return int(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _create_category(self) -> None:
        if self.workspace_id is None or self.services is None:
            QMessageBox.warning(self, "无法操作", "当前账号没有工作区")
            return
        name, ok = QInputDialog.getText(self, "新建类别", "类别名称")
        if not ok:
            return
        try:
            self.services.categories.create(self.workspace_id, {"name": name, "color": PRESET_COLORS[0]})
        except DomainError as exc:
            QMessageBox.warning(self, "无法创建类别", str(exc))
            return
        self._reload_categories()
        self._notify_changed()

    def _rename_category(self) -> None:
        category_id = self._selected_category_id()
        if self.workspace_id is None or self.services is None or category_id is None:
            return
        current = self.services.categories.get(self.workspace_id, category_id)
        if current is None:
            return
        name, ok = QInputDialog.getText(self, "重命名类别", "类别名称", text=current["name"])
        if not ok:
            return
        try:
            self.services.categories.rename(self.workspace_id, category_id, name)
        except DomainError as exc:
            QMessageBox.warning(self, "无法重命名", str(exc))
            return
        self._reload_categories()
        self._notify_changed()

    def _recolor_category(self) -> None:
        category_id = self._selected_category_id()
        if self.workspace_id is None or self.services is None or category_id is None:
            return
        current = self.services.categories.get(self.workspace_id, category_id)
        if current is None:
            return
        color, ok = QInputDialog.getItem(self, "更换颜色", "颜色", list(PRESET_COLORS), 0, False)
        if not ok:
            return
        try:
            self.services.categories.recolor(self.workspace_id, category_id, color)
        except DomainError as exc:
            QMessageBox.warning(self, "无法更换颜色", str(exc))
            return
        self._reload_categories()
        self._notify_changed()

    def _delete_category(self) -> None:
        category_id = self._selected_category_id()
        if self.workspace_id is None or self.services is None or category_id is None:
            return
        try:
            self.services.categories.delete(self.workspace_id, category_id)
        except DomainError as exc:
            QMessageBox.warning(self, "无法删除类别", str(exc))
            return
        self._reload_categories()
        self._notify_changed()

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
        self._notify_changed()

    def _import_new(self) -> None:
        if not self._is_admin():
            QMessageBox.warning(self, "无法操作", "只有管理员可以导入到新工作区")
            return
        source = self._pick_backup()
        if source is None:
            return
        try:
            result = self.backup.import_into_new_workspace(
                source,
                actor=self.auth.session if self.auth else None,
            )
        except BackupError as exc:
            QMessageBox.warning(self, "导入失败", str(exc))
            return
        self.status.setText(f"已导入到新工作区 #{result.workspace_id}")
        self._notify_changed()

    def _export_full(self) -> None:
        if not self._is_admin():
            QMessageBox.warning(self, "无法操作", "只有管理员可以导出 Full-instance")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 Full-instance", "pm-full-instance.zip", "ZIP (*.zip)"
        )
        if not path:
            return
        try:
            result = self.backup.export_full_instance(
                Path(path),
                actor=self.auth.session if self.auth else None,
            )
        except BackupError as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
            return
        self.status.setText(f"已导出 {result.path}")

    def _import_full(self) -> None:
        if not self._is_admin():
            QMessageBox.warning(self, "无法操作", "只有管理员可以恢复 Full-instance")
            return
        path, _ = QFileDialog.getOpenFileName(self, "选择 Full-instance", "", "ZIP (*.zip)")
        if not path:
            return
        confirm = QMessageBox.question(
            self,
            "确认恢复",
            "Full-instance 恢复会替换本机全部工作区和用户。继续？",
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        dialog = RestoreAdminPasswordDialog(self)
        if dialog.exec() != RestoreAdminPasswordDialog.DialogCode.Accepted:
            return
        try:
            result = self.backup.import_full_instance(
                Path(path),
                actor=self.auth.session if self.auth else None,
                admin_password=dialog.password,
            )
        except BackupError as exc:
            QMessageBox.warning(self, "恢复失败", str(exc))
            return
        extras = result.get("temporary_passwords") or {}
        summary = [
            f"已恢复 {result['workspaces']} 个工作区、{result['users']} 个用户。",
            "请使用刚才设置的管理员密码重新登录。",
        ]
        if extras:
            lines = [f"{email}: {password}" for email, password in extras.items()]
            summary.append("以下账号的一次性临时密码（登录后需立即修改）：")
            summary.extend(lines)
            summary.append("也可稍后在「用户」中重置这些账号的密码。")
        QMessageBox.information(self, "恢复完成", "\n".join(summary))
        self.status.setText(summary[0])
        self._notify_changed()

    def _notify_changed(self) -> None:
        if callable(self.on_data_changed):
            self.on_data_changed()


class UsersPage(QWidget):
    def __init__(self, auth: AuthService, users: UserRepository, workspaces: WorkspaceRepository, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.users = users
        self.workspaces = workspaces
        heading = QLabel("用户")
        heading.setObjectName("PageTitle")
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["ID", "邮箱", "显示名", "角色", "工作区", "密码状态"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        create = QPushButton("创建用户")
        create.clicked.connect(self._create)
        edit = QPushButton("编辑")
        edit.setObjectName("SecondaryButton")
        edit.clicked.connect(self._edit)
        reset = QPushButton("重置密码")
        reset.setObjectName("SecondaryButton")
        reset.clicked.connect(self._reset)
        delete = QPushButton("删除所选用户")
        delete.setObjectName("SecondaryButton")
        delete.clicked.connect(self._delete)
        buttons = QHBoxLayout()
        buttons.addWidget(create)
        buttons.addWidget(edit)
        buttons.addWidget(reset)
        buttons.addWidget(delete)
        buttons.addStretch()
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addLayout(buttons)
        layout.addWidget(self.table)
        polish_page(self)

    def reload(self) -> None:
        records = self.users.list_all()
        self.table.setRowCount(len(records))
        for index, row in enumerate(records):
            values = [
                str(row["id"]),
                row["email"],
                row["display_name"],
                row["role"],
                row.get("workspace_name") or "",
                "待修改" if row.get("must_rotate_password") else "正常",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
                self.table.setItem(index, column, item)

    def _selected_user(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        return self.users.get(int(item.data(Qt.ItemDataRole.UserRole)))

    def _create(self) -> None:
        dialog = CreateUserDialog(self.auth, self.workspaces, parent=self)
        dialog.exec()
        self.reload()

    def _edit(self) -> None:
        user = self._selected_user()
        if user is None:
            return
        dialog = EditUserDialog(self.auth, self.workspaces, user, parent=self)
        dialog.exec()
        self.reload()

    def _reset(self) -> None:
        user = self._selected_user()
        if user is None:
            return
        dialog = ResetPasswordDialog(self.auth, user, parent=self)
        dialog.exec()
        self.reload()

    def _delete(self) -> None:
        session = self.auth.session
        user = self._selected_user()
        if session is None or user is None:
            return
        try:
            self.auth.delete_user(session, int(user["id"]))
        except AuthError as exc:
            QMessageBox.warning(self, "无法删除用户", str(exc))
            return
        self.reload()


class WorkspacesPage(QWidget):
    workspaceChosen = Signal()

    def __init__(self, auth: AuthService, workspaces: WorkspaceRepository, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.workspaces = workspaces
        heading = QLabel("工作区")
        heading.setObjectName("PageTitle")
        self.hint = QLabel("")
        self.hint.setObjectName("Muted")
        self.hint.setWordWrap(True)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["ID", "名称", "成员数"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.name = QLineEdit()
        create = QPushButton("创建工作区")
        create.clicked.connect(self._create)
        rename = QPushButton("重命名")
        rename.setObjectName("SecondaryButton")
        rename.clicked.connect(self._rename)
        assign = QPushButton("设为我的工作区")
        assign.clicked.connect(self._assign)
        delete = QPushButton("删除所选工作区")
        delete.setObjectName("SecondaryButton")
        delete.clicked.connect(self._delete)
        form = QHBoxLayout()
        form.addWidget(self.name, 1)
        form.addWidget(create)
        buttons = QHBoxLayout()
        buttons.addWidget(rename)
        buttons.addWidget(assign)
        buttons.addWidget(delete)
        buttons.addStretch()
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(self.hint)
        layout.addLayout(form)
        layout.addLayout(buttons)
        layout.addWidget(self.table)
        polish_page(self)

    def reload(self) -> None:
        session = self.auth.session
        if session and session.workspace_id is None:
            self.hint.setText("当前管理员还没有工作区。创建后点「设为我的工作区」。")
        else:
            self.hint.setText("一个工作区里可以有多名用户。普通用户必须属于一个工作区。")
        records = self.workspaces.list_all()
        self.table.setRowCount(len(records))
        for index, row in enumerate(records):
            id_item = QTableWidgetItem(str(row["id"]))
            id_item.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
            self.table.setItem(index, 0, id_item)
            self.table.setItem(index, 1, QTableWidgetItem(row["name"]))
            self.table.setItem(index, 2, QTableWidgetItem(str(row["member_count"])))

    def _selected_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return int(item.data(Qt.ItemDataRole.UserRole)) if item else None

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

    def _rename(self) -> None:
        session = self.auth.session
        workspace_id = self._selected_id()
        if session is None or workspace_id is None:
            return
        current = self.workspaces.get(workspace_id)
        if current is None:
            return
        name, ok = QInputDialog.getText(self, "重命名工作区", "名称", text=current["name"])
        if not ok:
            return
        try:
            self.auth.rename_workspace(session, workspace_id, name)
        except (AuthError, ValueError) as exc:
            QMessageBox.warning(self, "无法重命名", str(exc))
            return
        self.reload()
        self.workspaceChosen.emit()

    def _assign(self) -> None:
        session = self.auth.session
        workspace_id = self._selected_id()
        if session is None or workspace_id is None:
            return
        try:
            self.auth.update_user(session, session.user_id, {"workspace_id": workspace_id})
        except AuthError as exc:
            QMessageBox.warning(self, "无法切换工作区", str(exc))
            return
        self.workspaceChosen.emit()

    def _delete(self) -> None:
        session = self.auth.session
        workspace_id = self._selected_id()
        if session is None or workspace_id is None:
            return
        confirm = QMessageBox.question(self, "删除工作区", "删除工作区会清除其中的业务数据和本地附件，确认？")
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            self.auth.delete_workspace(session, workspace_id)
        except (AuthError, ValueError) as exc:
            QMessageBox.warning(self, "无法删除工作区", str(exc))
            return
        self.reload()
        self.workspaceChosen.emit()
