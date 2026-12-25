from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.backup.service import BackupService
from pmdesktop.platform.paths import AppPaths
from pmdesktop.repository.connection import Database
from pmdesktop.repository.users import UserRepository
from pmdesktop.repository.workspaces import WorkspaceRepository
from pmdesktop.services.auth import AuthService
from pmdesktop.ui.pages import (
    DashboardPage,
    PlaceholderPage,
    SettingsPage,
    UnassignedPage,
    UsersPage,
    WorkspacesPage,
)
from pmdesktop.ui.theme import apply_theme


NAV_ITEMS = (
    ("dashboard", "总览"),
    ("projects", "项目"),
    ("gantt", "甘特图"),
    ("costs", "费用"),
    ("inbox", "收件箱"),
    ("settings", "设置"),
    ("users", "用户"),
    ("workspaces", "工作区"),
)


class MainWindow(QMainWindow):
    def __init__(
        self,
        *,
        db: Database,
        paths: AppPaths,
        auth: AuthService,
        backup: BackupService,
        users: UserRepository,
        workspaces: WorkspaceRepository,
    ):
        super().__init__()
        self.db = db
        self.paths = paths
        self.auth = auth
        self.backup = backup
        self.users = users
        self.workspaces = workspaces
        self.theme = paths.load_config().get("theme") or "light"
        self.setWindowTitle("Personal PM Desktop")
        self.resize(1100, 720)

        self.user_label = QLabel()
        self.workspace_label = QLabel()
        self.workspace_label.setObjectName("Muted")
        theme_btn = QPushButton("切换主题")
        theme_btn.setObjectName("SecondaryButton")
        theme_btn.clicked.connect(self.toggle_theme)
        logout_btn = QPushButton("切换账号 / 退出")
        logout_btn.setObjectName("SecondaryButton")
        logout_btn.clicked.connect(self.logout_requested)

        top = QFrame()
        top.setObjectName("TopBar")
        top_layout = QHBoxLayout(top)
        top_layout.addWidget(self.user_label)
        top_layout.addWidget(self.workspace_label)
        top_layout.addStretch()
        top_layout.addWidget(theme_btn)
        top_layout.addWidget(logout_btn)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QPushButton] = {}
        sidebar = QFrame()
        sidebar.setObjectName("SideBar")
        sidebar.setFixedWidth(180)
        side_layout = QVBoxLayout(sidebar)
        brand = QLabel("Personal PM")
        brand.setStyleSheet("font-size: 16px; font-weight: 700; padding: 8px;")
        side_layout.addWidget(brand)
        for key, label in NAV_ITEMS:
            button = QPushButton(label)
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, name=key: self.show_page(name))
            self.nav_group.addButton(button)
            self.nav_buttons[key] = button
            side_layout.addWidget(button)
        side_layout.addStretch()

        self.stack = QStackedWidget()
        self.pages = {
            "unassigned": UnassignedPage(),
            "dashboard": DashboardPage(),
            "projects": PlaceholderPage("项目", "项目列表与任务编辑将在 M2 提供。当前可先通过设置导入备份。"),
            "gantt": PlaceholderPage("甘特图", "甘特图将在 M2 提供。"),
            "costs": PlaceholderPage("费用", "费用管理将在 M3 提供。"),
            "inbox": PlaceholderPage("收件箱", "收件箱将在 M3 提供。"),
            "settings": SettingsPage(backup),
            "users": UsersPage(auth, users, workspaces),
            "workspaces": WorkspacesPage(auth, workspaces),
        }
        for page in self.pages.values():
            self.stack.addWidget(page)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.addWidget(sidebar)
        body.addWidget(self.stack, 1)

        root = QWidget()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.addWidget(top)
        root_layout.addLayout(body, 1)
        self.setCentralWidget(root)
        self.refresh_session_ui()

    def logout_requested(self) -> None:
        self.auth.logout()
        self.close()

    def toggle_theme(self) -> None:
        self.theme = "dark" if self.theme == "light" else "light"
        self.paths.save_config({"theme": self.theme})
        app = self.window().windowHandle()
        from PySide6.QtWidgets import QApplication

        instance = QApplication.instance()
        if instance is not None:
            apply_theme(instance, self.theme)

    def refresh_session_ui(self) -> None:
        session = self.auth.refresh_session()
        if session is None:
            return
        self.user_label.setText(f"{session.display_name} · {session.email}")
        workspace = session.workspace_name or "未分配工作区"
        self.workspace_label.setText(workspace)
        is_admin = session.is_admin
        self.nav_buttons["users"].setVisible(is_admin)
        self.nav_buttons["workspaces"].setVisible(is_admin)
        settings = self.pages["settings"]
        assert isinstance(settings, SettingsPage)
        settings.set_workspace(session.workspace_id)
        dashboard = self.pages["dashboard"]
        assert isinstance(dashboard, DashboardPage)
        dashboard.reload(self.db, session.workspace_id)
        users_page = self.pages["users"]
        workspaces_page = self.pages["workspaces"]
        assert isinstance(users_page, UsersPage)
        assert isinstance(workspaces_page, WorkspacesPage)
        if is_admin:
            users_page.reload()
            workspaces_page.reload()
        if session.workspace_id is None and not is_admin:
            self.show_page("unassigned")
        else:
            self.show_page("dashboard")

    def show_page(self, name: str) -> None:
        session = self.auth.session
        if session and session.workspace_id is None and not session.is_admin and name not in {"settings", "unassigned"}:
            name = "unassigned"
        page = self.pages[name]
        self.stack.setCurrentWidget(page)
        if name in self.nav_buttons:
            self.nav_buttons[name].setChecked(True)
        if name == "dashboard":
            dashboard = self.pages["dashboard"]
            assert isinstance(dashboard, DashboardPage)
            dashboard.reload(self.db, session.workspace_id if session else None)
