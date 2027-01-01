#!/usr/bin/env python3
"""Capture v1.2 archive screenshots with fictional sample data."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog

from pmdesktop.ui.app import bootstrap, ensure_application
from pmdesktop.ui.archive_page import confirm_archive
from pmdesktop.ui.main_window import MainWindow
from pmdesktop.ui.theme import apply_theme


def seed(context) -> int:
    auth = context.auth
    auth.complete_initial_setup("demo.admin@example.com", "sample-password-ok", "示例管理员")
    workspace = auth.create_workspace(auth.session, "示例工作区")
    auth.update_user(auth.session, auth.session.user_id, {"workspace_id": workspace["id"]})
    session = auth.refresh_session()
    workspace_id = session.workspace_id
    from pmdesktop.services.workspace import WorkspaceServices

    services = WorkspaceServices(context.db, context.attachments)
    active = services.projects.create(
        workspace_id,
        {"name": "示例项目 A", "color": "#0071e3", "start_date": "2026-12-01", "end_date": "2027-01-31"},
    )
    archived = services.projects.create(
        workspace_id,
        {"name": "示例归档项目", "color": "#8e8e93", "start_date": "2026-10-01", "end_date": "2026-11-30"},
    )
    services.tasks.create(
        workspace_id,
        active["id"],
        {"name": "需求整理", "status": "progress", "start_date": "2027-01-01", "end_date": "2027-01-08", "progress": 40},
    )
    task = services.tasks.create(
        workspace_id,
        archived["id"],
        {"name": "归档任务", "status": "done", "start_date": "2026-10-02", "end_date": "2026-10-06", "progress": 100},
    )
    services.costs.create(
        workspace_id,
        {
            "project_id": archived["id"],
            "name": "归档差旅",
            "category": "差旅",
            "amount": 66,
            "spent_at": "2026-10-08",
        },
    )
    note = Path("/tmp/yinglong-archive-note.txt")
    note.write_text("fictional archive attachment", encoding="utf-8")
    context.attachments.save_path(workspace_id, "task", task["id"], note)
    services.projects.archive(workspace_id, archived["id"])
    return archived["id"]


def main() -> int:
    out = Path("docs/screenshots/v1.2")
    out.mkdir(parents=True, exist_ok=True)
    data_dir = Path("/tmp/yinglong-v12-screenshot-data")
    if data_dir.exists():
        shutil.rmtree(data_dir)
    data_dir.mkdir(parents=True)

    app = ensure_application(["yinglong-v12-screenshots"])
    context = bootstrap(str(data_dir))
    try:
        archived_id = seed(context)
        apply_theme(app, "light")
        window = MainWindow(
            db=context.db,
            paths=context.paths,
            auth=context.auth,
            backup=context.backup,
            users=context.users,
            workspaces=context.workspaces,
            attachments=context.attachments,
        )
        window.resize(1360, 900)
        window.show()
        QApplication.processEvents()

        window.show_page("dashboard")
        for _ in range(6):
            QApplication.processEvents()
        window.grab().save(str(out / "overview-excludes-archived.png"), "PNG")

        window.show_page("archive")
        for _ in range(6):
            QApplication.processEvents()
        window.grab().save(str(out / "archive-list.png"), "PNG")

        archive = window.pages["archive"]
        archive.search.setText("没有这个项目")
        for _ in range(4):
            QApplication.processEvents()
        window.grab().save(str(out / "archive-list-empty.png"), "PNG")
        archive.search.clear()
        for _ in range(4):
            QApplication.processEvents()

        archive._show_detail(archived_id)
        archive.show_detail_tab("tasks")
        for _ in range(8):
            QApplication.processEvents()
        window.grab().save(str(out / "archive-readonly.png"), "PNG")
        archive.show_detail_tab("gantt")
        for _ in range(8):
            QApplication.processEvents()
        window.grab().save(str(out / "archive-readonly-gantt.png"), "PNG")

        dialog_holder = {}

        def _capture_dialog():
            dialog = window.findChild(QDialog, "ArchiveConfirmDialog")
            if dialog is not None:
                dialog.grab().save(str(out / "archive-confirm.png"), "PNG")
                dialog_holder["done"] = True
                dialog.reject()

        from PySide6.QtCore import QTimer

        QTimer.singleShot(200, _capture_dialog)
        confirm_archive(window, "示例项目 A")
        if not (out / "archive-confirm.png").is_file():
            raise RuntimeError("archive confirmation screenshot was not captured")
        window.close()
        return 0
    finally:
        context.close()


if __name__ == "__main__":
    raise SystemExit(main())
