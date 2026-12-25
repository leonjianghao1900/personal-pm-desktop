from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.backup.service import BackupService
from pmdesktop.platform.paths import AppPaths
from pmdesktop.repository.connection import Database
from pmdesktop.repository.users import UserRepository
from pmdesktop.repository.workspaces import WorkspaceRepository
from pmdesktop.services.auth import AuthError, AuthService
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.dashboard_page import DashboardPage
from pmdesktop.ui.inbox_page import InboxPage
from pmdesktop.ui.pages import (
    PlaceholderPage,
    SettingsPage,
    UnassignedPage,
    UsersPage,
    WorkspacesPage,
)
from pmdesktop.ui.projects_page import ProjectsPage
from pmdesktop.ui.tasks_page import TasksPage
from pmdesktop.ui.theme import apply_theme


NAV_ITEMS = (
    ("dashboard", "总览"),
    ("projects", "项目"),
    ("tasks", "任务"),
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
        attachments: AttachmentManager,
    ):
        super().__init__()
        self.db = db
        self.paths = paths
        self.auth = auth
        self.backup = backup
        self.users = users
        self.workspaces = workspaces
        self.attachments = attachments
        self.services = WorkspaceServices(db, attachments)
        self.theme = paths.load_config().get("theme") or "light"
        self._pending_gantt_project_id: int | None = None
        self.setWindowTitle("Personal PM Desktop")
        self.resize(1180, 760)

        self.user_label = QLabel()
        self.workspace_label = QLabel()
        self.workspace_label.setObjectName("Muted")
        self.workspace_combo = QComboBox()
        self.workspace_combo.setMinimumWidth(160)
        self.workspace_combo.currentIndexChanged.connect(self._switch_workspace)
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
        top_layout.addWidget(self.workspace_combo)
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
        settings = SettingsPage(backup)
        settings.on_data_changed = self.refresh_all_views
        dashboard = DashboardPage(self.services)
        dashboard.openTask.connect(self._open_task)
        dashboard.openProject.connect(self.open_project_tasks)
        projects = ProjectsPage(self.services)
        projects.openTasks.connect(self.open_project_tasks)
        projects.openGantt.connect(self.open_gantt_for_project)
        projects.dataChanged.connect(self.refresh_all_views)
        tasks = TasksPage(self.services)
        tasks.dataChanged.connect(self.refresh_all_views)
        inbox = InboxPage(self.services)
        inbox.dataChanged.connect(self.refresh_all_views)
        self.pages = {
            "unassigned": UnassignedPage(),
            "dashboard": dashboard,
            "projects": projects,
            "tasks": tasks,
            "gantt": PlaceholderPage("甘特图", "甘特图将在后续里程碑提供。可先在任务页管理依赖。"),
            "costs": PlaceholderPage("费用", "费用管理将在后续里程碑提供。"),
            "inbox": inbox,
            "settings": settings,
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
        from PySide6.QtWidgets import QApplication

        instance = QApplication.instance()
        if instance is not None:
            apply_theme(instance, self.theme)
        dashboard = self.pages["dashboard"]
        assert isinstance(dashboard, DashboardPage)
        dashboard.apply_theme(self.theme)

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
        self._reload_workspace_combo(session)
        settings = self.pages["settings"]
        assert isinstance(settings, SettingsPage)
        settings.set_workspace(session.workspace_id)
        users_page = self.pages["users"]
        workspaces_page = self.pages["workspaces"]
        assert isinstance(users_page, UsersPage)
        assert isinstance(workspaces_page, WorkspacesPage)
        if is_admin:
            users_page.reload()
            workspaces_page.reload()
        self.refresh_all_views()
        if session.workspace_id is None and not is_admin:
            self.show_page("unassigned")
        else:
            self.show_page("dashboard")

    def refresh_all_views(self) -> None:
        session = self.auth.refresh_session()
        workspace_id = session.workspace_id if session else None
        dashboard = self.pages["dashboard"]
        projects = self.pages["projects"]
        tasks = self.pages["tasks"]
        inbox = self.pages["inbox"]
        assert isinstance(dashboard, DashboardPage)
        assert isinstance(projects, ProjectsPage)
        assert isinstance(tasks, TasksPage)
        assert isinstance(inbox, InboxPage)
        dashboard.apply_theme(self.theme)
        dashboard.reload(workspace_id)
        projects.reload(workspace_id)
        tasks.reload(workspace_id)
        inbox.reload(workspace_id)
        settings = self.pages["settings"]
        assert isinstance(settings, SettingsPage)
        settings.set_workspace(workspace_id)
        if session is not None:
            self.workspace_label.setText(session.workspace_name or "未分配工作区")

    def show_page(self, name: str) -> None:
        session = self.auth.session
        if session and session.workspace_id is None and not session.is_admin and name not in {"settings", "unassigned"}:
            name = "unassigned"
        page = self.pages[name]
        self.stack.setCurrentWidget(page)
        if name in self.nav_buttons:
            self.nav_buttons[name].setChecked(True)
        if name in {"dashboard", "projects", "tasks", "inbox"}:
            self.refresh_all_views()

    def open_project_tasks(self, project_id: int) -> None:
        tasks = self.pages["tasks"]
        assert isinstance(tasks, TasksPage)
        session = self.auth.session
        tasks.reload(session.workspace_id if session else None, project_id)
        self.show_page("tasks")

    def open_gantt_for_project(self, project_id: int) -> None:
        """Hook for the M3 Gantt view; currently records the project and opens tasks."""
        self._pending_gantt_project_id = project_id
        self.open_project_tasks(project_id)

    def _open_task(self, task_id: int) -> None:
        tasks = self.pages["tasks"]
        assert isinstance(tasks, TasksPage)
        self.show_page("tasks")
        tasks.open_task(task_id)

    def _reload_workspace_combo(self, session) -> None:
        self.workspace_combo.blockSignals(True)
        self.workspace_combo.clear()
        if session.is_admin:
            self.workspace_combo.setVisible(True)
            self.workspace_combo.addItem("未分配工作区", None)
            for row in self.workspaces.list_all():
                self.workspace_combo.addItem(row["name"], row["id"])
            index = self.workspace_combo.findData(session.workspace_id)
            if index >= 0:
                self.workspace_combo.setCurrentIndex(index)
        else:
            self.workspace_combo.setVisible(False)
        self.workspace_combo.blockSignals(False)

    def _switch_workspace(self) -> None:
        session = self.auth.session
        if session is None or not session.is_admin:
            return
        workspace_id = self.workspace_combo.currentData()
        if workspace_id == session.workspace_id:
            return
        try:
            self.auth.update_user(session, session.user_id, {"workspace_id": workspace_id})
        except AuthError:
            self._reload_workspace_combo(session)
            return
        self.refresh_session_ui()
