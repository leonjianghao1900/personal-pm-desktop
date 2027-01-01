from __future__ import annotations

import sys

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtWidgets import (
    QApplication,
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
from pmdesktop.branding import APP_DISPLAY_NAME, load_app_icon, logo_label
from pmdesktop.platform.chrome import apply_window_chrome
from pmdesktop.platform.paths import AppPaths
from pmdesktop.repository.connection import Database
from pmdesktop.repository.users import UserRepository
from pmdesktop.repository.workspaces import WorkspaceRepository
from pmdesktop.services.auth import AuthError, AuthService
from pmdesktop.services.idle_lock import IdleLockController, normalize_idle_minutes
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.costs_page import CostsPage
from pmdesktop.ui.dashboard_page import DashboardPage
from pmdesktop.ui.dialogs.lock_dialog import LockDialog
from pmdesktop.ui.dialogs.password_dialog import ChangePasswordDialog
from pmdesktop.ui.gantt_page import GanttPage
from pmdesktop.ui.icons import icon_size, nav_icon
from pmdesktop.ui.inbox_page import InboxPage
from pmdesktop.ui.pages import (
    SettingsPage,
    UnassignedPage,
    UsersPage,
    WorkspacesPage,
)
from pmdesktop.ui.archive_page import ArchivePage
from pmdesktop.ui.projects_page import ProjectsPage
from pmdesktop.ui.tasks_page import TasksPage
from pmdesktop.ui.theme import apply_theme
from pmdesktop.ui.widgets.account_menu import AccountMenu
from pmdesktop.ui.widgets.page_canvas import PageCanvas


NAV_ITEMS = (
    ("dashboard", "总览"),
    ("projects", "项目"),
    ("tasks", "任务"),
    ("gantt", "甘特图"),
    ("costs", "费用"),
    ("inbox", "收件箱"),
    ("archive", "归档"),
    ("settings", "设置"),
    ("users", "用户"),
    ("workspaces", "工作区"),
)

ACTIVITY_EVENTS = {
    QEvent.Type.MouseMove,
    QEvent.Type.MouseButtonPress,
    QEvent.Type.KeyPress,
    QEvent.Type.Wheel,
    QEvent.Type.TouchBegin,
}


class _ActivityFilter(QObject):
    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self.window = window

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() in ACTIVITY_EVENTS:
            self.window.note_activity()
        return False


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
        app_for_chrome = QApplication.instance()
        if app_for_chrome is not None:
            app_for_chrome.setProperty(
                "disableNativeChrome",
                bool(paths.load_config().get("disable_native_chrome")),
            )
        self._pending_gantt_project_id: int | None = None
        self.idle = IdleLockController(normalize_idle_minutes(paths.load_config().get("idle_lock_minutes")))
        self._lock_open = False
        self.setWindowTitle(APP_DISPLAY_NAME)
        icon = load_app_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)
        self.resize(1180, 760)
        if sys.platform == "darwin":
            self.setUnifiedTitleAndToolBarOnMac(True)

        # Kept for existing tests and workspace switching; hidden from the chrome.
        self.user_label = QLabel()
        self.user_label.hide()
        self.workspace_label = QLabel()
        self.workspace_label.setObjectName("Muted")
        self.workspace_label.hide()
        self.workspace_combo = QComboBox()
        self.workspace_combo.hide()
        self.workspace_combo.currentIndexChanged.connect(self._switch_workspace)

        self.account_menu = AccountMenu()
        self.account_menu.themeToggled.connect(self.toggle_theme)
        self.account_menu.lockRequested.connect(self.lock_session)
        self.account_menu.logoutRequested.connect(self.logout_requested)
        self.account_menu.workspaceChosen.connect(self._choose_workspace)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QPushButton] = {}
        self.sidebar = QFrame()
        self.sidebar.setObjectName("SideBar")
        self.sidebar.setFixedWidth(228)
        side_layout = QVBoxLayout(self.sidebar)
        titlebar_inset = 28 if sys.platform == "darwin" else 8
        side_layout.setContentsMargins(10, titlebar_inset, 10, 12)
        side_layout.setSpacing(4)
        brand_row = QWidget()
        brand_layout = QHBoxLayout(brand_row)
        brand_layout.setContentsMargins(8, 8, 8, 12)
        brand_layout.addWidget(logo_label(28))
        brand = QLabel(APP_DISPLAY_NAME)
        brand.setObjectName("BrandTitle")
        brand_layout.addWidget(brand, 1)
        side_layout.addWidget(brand_row)
        for key, label in NAV_ITEMS:
            button = QPushButton(label)
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setIconSize(icon_size())
            button.clicked.connect(lambda _checked=False, name=key: self.show_page(name))
            self.nav_group.addButton(button)
            self.nav_buttons[key] = button
            side_layout.addWidget(button)
        side_layout.addStretch()
        side_layout.addWidget(self.account_menu)
        side_layout.addWidget(self.user_label)
        side_layout.addWidget(self.workspace_label)
        side_layout.addWidget(self.workspace_combo)

        self.stack = QStackedWidget()
        settings = SettingsPage(backup, auth=auth, paths=paths, services=self.services)
        settings.on_data_changed = self.refresh_all_views
        settings.idleTimeoutChanged.connect(self._set_idle_timeout)
        settings.nativeChromeChanged.connect(self._set_native_chrome_disabled)
        dashboard = DashboardPage(self.services)
        dashboard.openTask.connect(self._open_task)
        dashboard.openProject.connect(self.open_project_tasks)
        projects = ProjectsPage(self.services)
        projects.openTasks.connect(self.open_project_tasks)
        projects.openGantt.connect(self.open_gantt_for_project)
        projects.dataChanged.connect(self.refresh_all_views)
        tasks = TasksPage(self.services)
        tasks.dataChanged.connect(self.refresh_all_views)
        gantt = GanttPage(self.services)
        gantt.dataChanged.connect(self.refresh_all_views)
        costs = CostsPage(self.services)
        costs.dataChanged.connect(self.refresh_all_views)
        inbox = InboxPage(self.services)
        inbox.dataChanged.connect(self.refresh_all_views)
        archive = ArchivePage(self.services)
        archive.dataChanged.connect(self.refresh_all_views)
        users_page = UsersPage(auth, users, workspaces)
        workspaces_page = WorkspacesPage(auth, workspaces)
        workspaces_page.workspaceChosen.connect(self.refresh_session_ui)
        self.pages = {
            "unassigned": UnassignedPage(),
            "dashboard": dashboard,
            "projects": projects,
            "tasks": tasks,
            "gantt": gantt,
            "costs": costs,
            "inbox": inbox,
            "archive": archive,
            "settings": settings,
            "users": users_page,
            "workspaces": workspaces_page,
        }
        for page in self.pages.values():
            self.stack.addWidget(page)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self.sidebar)
        self.page_canvas = PageCanvas()
        canvas_layout = QVBoxLayout(self.page_canvas)
        canvas_layout.setContentsMargins(0, 0, 0, 0)
        canvas_layout.addWidget(self.stack)
        body.addWidget(self.page_canvas, 1)

        root = QWidget()
        root.setObjectName("WindowRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.addLayout(body, 1)
        self.setCentralWidget(root)

        self._activity_filter = _ActivityFilter(self)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._activity_filter)
            apply_theme(app, self.theme)
        self.idle_timer = QTimer(self)
        self.idle_timer.setInterval(1000)
        self.idle_timer.timeout.connect(self._idle_tick)
        self.idle_timer.start()
        self._refresh_nav_icons()
        self.refresh_session_ui()
        QTimer.singleShot(0, self._apply_chrome)
        QTimer.singleShot(0, self._maybe_force_password_rotation)

    def logout_requested(self) -> None:
        self.auth.logout()
        self.close()

    def toggle_theme(self) -> None:
        self.theme = "dark" if self.theme == "light" else "light"
        self.paths.save_config({"theme": self.theme})
        instance = QApplication.instance()
        if instance is not None:
            apply_theme(instance, self.theme)
        dashboard = self.pages["dashboard"]
        costs = self.pages["costs"]
        gantt = self.pages["gantt"]
        assert isinstance(dashboard, DashboardPage)
        assert isinstance(costs, CostsPage)
        assert isinstance(gantt, GanttPage)
        dashboard.apply_theme(self.theme)
        costs.apply_theme(self.theme)
        gantt.apply_theme(self.theme)
        self.page_canvas.update()
        self._refresh_nav_icons()
        self._apply_chrome()

    def note_activity(self) -> None:
        if not self.idle.locked:
            self.idle.note_activity()

    def lock_session(self) -> None:
        if self.auth.session is None or self._lock_open:
            return
        self.idle.lock_now()
        self._lock_open = True
        dialog = LockDialog(self.auth, parent=self)
        result = dialog.exec()
        self._lock_open = False
        if dialog.logout_requested or result != LockDialog.DialogCode.Accepted:
            self.logout_requested()
            return
        self.idle.unlock()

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
        elif session.workspace_id is None and is_admin:
            self.show_page("workspaces")
        else:
            self.show_page("dashboard")

    def refresh_all_views(self) -> None:
        session = self.auth.refresh_session()
        workspace_id = session.workspace_id if session else None
        dashboard = self.pages["dashboard"]
        projects = self.pages["projects"]
        tasks = self.pages["tasks"]
        gantt = self.pages["gantt"]
        costs = self.pages["costs"]
        inbox = self.pages["inbox"]
        assert isinstance(dashboard, DashboardPage)
        assert isinstance(projects, ProjectsPage)
        assert isinstance(tasks, TasksPage)
        assert isinstance(gantt, GanttPage)
        assert isinstance(costs, CostsPage)
        assert isinstance(inbox, InboxPage)
        dashboard.apply_theme(self.theme)
        costs.apply_theme(self.theme)
        gantt.apply_theme(self.theme)
        dashboard.reload(workspace_id)
        projects.reload(workspace_id)
        tasks.reload(workspace_id)
        gantt.reload(workspace_id, self._pending_gantt_project_id or gantt.project_id)
        if gantt.project_id is not None:
            self._pending_gantt_project_id = gantt.project_id
        costs.reload(workspace_id)
        inbox.reload(workspace_id)
        archive = self.pages["archive"]
        assert isinstance(archive, ArchivePage)
        archive.reload(workspace_id)
        settings = self.pages["settings"]
        assert isinstance(settings, SettingsPage)
        settings.set_workspace(workspace_id)
        if session is not None:
            self.workspace_label.setText(session.workspace_name or "未分配工作区")
            self._sync_account_menu(session)

    def show_page(self, name: str) -> None:
        session = self.auth.session
        if session and session.workspace_id is None and not session.is_admin and name not in {"settings", "unassigned"}:
            name = "unassigned"
        if session and session.is_admin and session.workspace_id is None and name not in {
            "settings",
            "users",
            "workspaces",
        }:
            name = "workspaces"
        page = self.pages[name]
        self.stack.setCurrentWidget(page)
        if name in self.nav_buttons:
            self.nav_buttons[name].setChecked(True)
        self._refresh_nav_icons()
        if name in {"dashboard", "projects", "tasks", "gantt", "costs", "inbox", "archive"}:
            self.refresh_all_views()

    def open_project_tasks(self, project_id: int) -> None:
        tasks = self.pages["tasks"]
        assert isinstance(tasks, TasksPage)
        session = self.auth.session
        tasks.reload(session.workspace_id if session else None, project_id)
        self.show_page("tasks")

    def open_gantt_for_project(self, project_id: int) -> None:
        self._pending_gantt_project_id = project_id
        gantt = self.pages["gantt"]
        assert isinstance(gantt, GanttPage)
        session = self.auth.session
        gantt.reload(session.workspace_id if session else None, project_id)
        self.show_page("gantt")

    def _open_task(self, task_id: int) -> None:
        tasks = self.pages["tasks"]
        assert isinstance(tasks, TasksPage)
        self.show_page("tasks")
        tasks.open_task(task_id)

    def _reload_workspace_combo(self, session) -> None:
        self.workspace_combo.blockSignals(True)
        self.workspace_combo.clear()
        if session.is_admin:
            self.workspace_combo.setVisible(False)
            self.workspace_combo.addItem("未分配工作区", None)
            for row in self.workspaces.list_all():
                self.workspace_combo.addItem(row["name"], row["id"])
            index = self.workspace_combo.findData(session.workspace_id)
            if index >= 0:
                self.workspace_combo.setCurrentIndex(index)
        else:
            self.workspace_combo.setVisible(False)
        self.workspace_combo.blockSignals(False)
        self._sync_account_menu(session)

    def _sync_account_menu(self, session) -> None:
        workspaces: list[tuple[str, object]] = []
        if session.is_admin:
            workspaces.append(("未分配工作区", None))
            for row in self.workspaces.list_all():
                workspaces.append((row["name"], row["id"]))
        self.account_menu.set_session(
            display_name=session.display_name,
            email=session.email,
            workspace_name=session.workspace_name or "未分配工作区",
            workspaces=workspaces,
            current_workspace=session.workspace_id,
            is_admin=session.is_admin,
        )

    def _choose_workspace(self, workspace_id) -> None:
        index = self.workspace_combo.findData(workspace_id)
        if index >= 0:
            self.workspace_combo.setCurrentIndex(index)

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

    def _refresh_nav_icons(self) -> None:
        for key, button in self.nav_buttons.items():
            button.setIcon(nav_icon(key, self.theme, selected=button.isChecked()))

    def _set_native_chrome_disabled(self, disabled: bool) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setProperty("disableNativeChrome", bool(disabled))
        self._apply_chrome()

    def _apply_chrome(self) -> None:
        apply_window_chrome(self, self.theme)

    def _set_idle_timeout(self, minutes: int) -> None:
        self.idle.set_timeout_minutes(minutes)

    def _idle_tick(self) -> None:
        if self.idle.tick(1000):
            self.lock_session()

    def _maybe_force_password_rotation(self) -> None:
        session = self.auth.refresh_session()
        if session is None or not session.must_rotate_password:
            return
        dialog = ChangePasswordDialog(self.auth, forced=True, parent=self)
        if dialog.exec() != ChangePasswordDialog.DialogCode.Accepted:
            self.logout_requested()
