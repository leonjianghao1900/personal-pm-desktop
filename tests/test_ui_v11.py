"""v1.1 UI: custom calendar, account menu, chrome fallback, packaging names."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from PySide6.QtWidgets import QApplication, QCalendarWidget

from pmdesktop.platform.chrome import apply_window_chrome, chrome_status
from pmdesktop.platform.paths import APP_DIR_NAME
from pmdesktop.services.updates import is_recognized_asset, matching_release_assets
from pmdesktop.ui.app import ensure_application
from pmdesktop.ui.main_window import NAV_ITEMS, MainWindow
from pmdesktop.ui.theme import apply_theme
from pmdesktop.ui.widgets.month_calendar import MonthCalendar

REPO_ROOT = Path(__file__).resolve().parents[1]


def _window(admin_env):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = ensure_application()
    apply_theme(app, "light")
    window = MainWindow(
        db=admin_env["db"],
        paths=admin_env["paths"],
        auth=admin_env["auth"],
        backup=admin_env["backup"],
        users=admin_env["users"],
        workspaces=admin_env["workspaces"],
        attachments=admin_env["attachments"],
    )
    window.show()
    return app, window


def test_month_calendar_selects_day_and_shows_empty_state():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    ensure_application()
    calendar = MonthCalendar()
    calendar.set_tasks(
        [
            {
                "id": 7,
                "name": "示例任务",
                "status": "progress",
                "start_date": "2026-12-01",
                "end_date": "2026-12-03",
            }
        ]
    )
    calendar._year = 2026
    calendar._month = 12
    calendar._selected = date(2026, 12, 2)
    calendar._rebuild()
    assert calendar.selected_iso() == "2026-12-02"
    calendar.show_tasks("2026-12-02", [{"id": 7, "name": "示例任务", "status": "progress", "project_name": "示例项目 A"}])
    assert calendar.task_list.count() == 1
    calendar.show_tasks("2026-12-20", [])
    assert calendar.task_list.isHidden()
    assert not calendar.empty_state.isHidden()
    assert "没有任务" in calendar.empty_state.text()
    from pmdesktop.util import today_local

    calendar.go_today()
    assert calendar.selected_iso() == today_local().isoformat()
    calendar.close()


def test_dashboard_calendar_is_not_qcalendarwidget(admin_env):
    app, window = _window(admin_env)
    try:
        dashboard = window.pages["dashboard"]
        assert dashboard.findChild(QCalendarWidget) is None
        assert isinstance(dashboard.calendar, MonthCalendar)
        dashboard.calendar.go_today()
        QApplication.processEvents()
    finally:
        window.close()
    del app


def test_account_menu_and_nav_icons(admin_env):
    app, window = _window(admin_env)
    try:
        assert window.findChild(type(window.sidebar), "TopBar") is None
        assert window.account_menu.user_label.text() == "Demo Admin"
        assert window.account_menu.avatar._letter == "D"
        for key, _label in NAV_ITEMS:
            button = window.nav_buttons[key]
            assert not button.icon().isNull()
        window.account_menu.themeToggled.emit()
        assert window.theme == "dark"
        window.account_menu.themeToggled.emit()
        assert window.theme == "light"
        status = apply_window_chrome(window, window.theme)
        assert status["effect"] == "solid"
        assert chrome_status()["effect"] == status["effect"]
        os.environ["YINGLONG_NO_VIBRANCY"] = "1"
        try:
            disabled = apply_window_chrome(window, window.theme)
            assert disabled["effect"] == "solid"
            assert disabled["error"] == "native chrome disabled"
        finally:
            os.environ.pop("YINGLONG_NO_VIBRANCY", None)
        from pmdesktop.ui.theme import load_qss

        qss = load_qss("light")
        assert "{{UI_FONT}}" not in qss
        assert "SF Pro Display" not in qss
        QApplication.processEvents()
    finally:
        window.close()
    del app


def test_packaging_uses_yinglong_names_and_keeps_data_dir():
    assert APP_DIR_NAME == "PersonalPMDesktop"
    spec = (REPO_ROOT / "packaging" / "personal-pm-desktop.spec").read_text(encoding="utf-8")
    installer = (REPO_ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8")
    dmg = (REPO_ROOT / "packaging" / "build_dmg.sh").read_text(encoding="utf-8")
    workflow = (REPO_ROOT / ".github" / "workflows" / "build-release.yml").read_text(encoding="utf-8")
    assert 'name="Yinglong"' in spec
    assert "Yinglong.app" in spec
    assert 'CFBundleName": "Yinglong"' in spec
    assert "应龙桌面" in spec
    assert "Yinglong.exe" in installer
    assert r"{localappdata}\Yinglong" in installer
    assert "8F3C2A71-6B4E-4D19-9C50-A1B2C3D4E5F6" in installer
    assert "PersonalPMDesktop" in installer
    assert "Yinglong-Setup-" in installer
    assert "Yinglong-${VERSION}-macos-${ARCH}.dmg" in dmg
    assert '-volname "Yinglong"' in dmg
    assert "Yinglong-Setup-" in workflow
    assert "dist/Yinglong/Yinglong.exe" in workflow
    assert is_recognized_asset("Yinglong-1.2.0-windows-x64.zip")
    assert is_recognized_asset("PersonalPMDesktop-1.0.0-macos-arm64.dmg")
    assert matching_release_assets(
        [{"name": "Yinglong-Setup-1.2.0.exe"}, {"name": "notes.txt"}, {"name": "PersonalPMDesktop-Setup-1.0.0.exe"}]
    ) == ["Yinglong-Setup-1.2.0.exe", "PersonalPMDesktop-Setup-1.0.0.exe"]
    assert "SF Pro Display" not in (REPO_ROOT / "src" / "pmdesktop" / "ui" / "themes" / "light.qss").read_text(encoding="utf-8")
    assert "NS_WINDOW_BELOW" in (REPO_ROOT / "src" / "pmdesktop" / "platform" / "chrome.py").read_text(encoding="utf-8")
    assert "Native cocoa window is not blank" in workflow
    assert "packaging/check_native_window.py" in workflow
