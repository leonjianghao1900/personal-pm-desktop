#!/usr/bin/env python3
"""Capture 应龙桌面 screenshots with fictional sample data."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from datetime import date
from pathlib import Path

PAGES = ("dashboard", "projects", "tasks", "gantt", "settings")
THEMES = ("light", "dark")


def seed(context) -> None:
    auth = context.auth
    auth.complete_initial_setup("demo.admin@example.com", "sample-password-ok", "示例管理员")
    workspace = auth.create_workspace(auth.session, "示例工作区")
    auth.update_user(auth.session, auth.session.user_id, {"workspace_id": workspace["id"]})
    session = auth.refresh_session()
    workspace_id = session.workspace_id
    from pmdesktop.services.workspace import WorkspaceServices

    services = WorkspaceServices(context.db, context.attachments)
    project_a = services.projects.create(
        workspace_id,
        {
            "name": "示例项目 A",
            "color": "#0071e3",
            "start_date": "2026-12-01",
            "end_date": "2027-01-31",
            "status": "active",
        },
    )
    project_b = services.projects.create(
        workspace_id,
        {
            "name": "示例项目 B",
            "color": "#34c759",
            "start_date": "2026-12-10",
            "end_date": "2027-02-15",
            "status": "active",
        },
    )
    project_c = services.projects.create(
        workspace_id,
        {
            "name": "示例项目 C",
            "color": "#af52de",
            "start_date": "2026-12-15",
            "end_date": "2027-03-01",
            "status": "active",
        },
    )
    from pmdesktop.util import today_local

    today = today_local()
    month = f"{today.year:04d}-{today.month:02d}"
    parent = services.tasks.create(
        workspace_id,
        project_a["id"],
        {
            "name": "需求整理",
            "status": "progress",
            "priority": "high",
            "start_date": f"{month}-01",
            "end_date": f"{month}-08",
            "progress": 40,
        },
    )
    services.tasks.add_subtask(
        workspace_id,
        parent["id"],
        {
            "name": "访谈纪要",
            "status": "todo",
            "priority": "normal",
            "start_date": f"{month}-02",
            "end_date": f"{month}-04",
        },
    )
    follow = services.tasks.create(
        workspace_id,
        project_a["id"],
        {
            "name": "界面走查",
            "status": "todo",
            "priority": "normal",
            "start_date": f"{month}-10",
            "end_date": f"{month}-18",
        },
    )
    services.dependencies.add(workspace_id, follow["id"], parent["id"], "FS")
    services.tasks.create(
        workspace_id,
        project_a["id"],
        {
            "name": "评审",
            "status": "todo",
            "priority": "urgent",
            "start_date": f"{month}-20",
            "end_date": f"{month}-20",
            "is_milestone": 1,
        },
    )
    done = services.tasks.create(
        workspace_id,
        project_c["id"],
        {
            "name": "发布准备",
            "status": "done",
            "priority": "low",
            "start_date": f"{month}-06",
            "end_date": f"{month}-09",
            "progress": 100,
        },
    )
    note = Path("/tmp/yinglong-sample-note.txt")
    note.write_text("sample attachment", encoding="utf-8")
    context.attachments.save_path(workspace_id, "task", done["id"], note)
    services.tasks.create(
        workspace_id,
        project_b["id"],
        {
            "name": "验收清单",
            "status": "delayed",
            "priority": "high",
            "start_date": f"{month}-02",
            "end_date": f"{month}-05",
            "progress": 20,
        },
    )
    services.costs.create(
        workspace_id,
        {
            "project_id": project_a["id"],
            "name": "示例物料",
            "category": "材料",
            "amount": 128.5,
            "spent_at": f"{month}-03",
        },
    )
    services.tasks.create(
        workspace_id,
        project_a["id"],
        {
            "name": "今日站会",
            "status": "progress",
            "start_date": today.isoformat(),
            "end_date": today.isoformat(),
            "progress": 10,
        },
    )
    for name, status in (
        ("风险核对", "todo"),
        ("客户回访", "delayed"),
        ("文档归档", "done"),
    ):
        services.tasks.create(
            workspace_id,
            project_a["id"],
            {
                "name": name,
                "status": status,
                "start_date": today.isoformat(),
                "end_date": today.isoformat(),
                "progress": 0 if status != "done" else 100,
            },
        )
    services.inbox.create(workspace_id, {"title": "示例点子：快捷筛选", "kind": "idea"})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="docs/screenshots/v1.1/after")
    parser.add_argument("--data-dir", default="")
    parser.add_argument("--native", action="store_true", help="Use the native Qt platform instead of offscreen")
    args = parser.parse_args(argv)

    if not args.native:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"

    from PySide6.QtWidgets import QApplication

    from pmdesktop.ui.app import bootstrap, ensure_application
    from pmdesktop.ui.main_window import MainWindow
    from pmdesktop.ui.theme import apply_theme

    out_dir = Path(args.out)
    data_dir = Path(args.data_dir) if args.data_dir else Path("/tmp/yinglong-screenshot-data")
    if data_dir.exists():
        shutil.rmtree(data_dir)
    data_dir.mkdir(parents=True)

    app = ensure_application(["yinglong-screenshots"])
    context = bootstrap(str(data_dir))
    try:
        seed(context)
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
        window.resize(1360, 1120)
        window.show()
        QApplication.processEvents()
        for theme in THEMES:
            if window.theme != theme:
                window.toggle_theme()
            QApplication.processEvents()
            for page in PAGES:
                window.show_page(page)
                for _ in range(6):
                    QApplication.processEvents()
                dest = out_dir / f"{page}-{theme}.png"
                dest.parent.mkdir(parents=True, exist_ok=True)
                window.grab().save(str(dest), "PNG")
                print(f"wrote {dest}")
                if page == "tasks":
                    tasks_page = window.pages["tasks"]
                    tasks_page._set_mode("board")
                    for _ in range(4):
                        QApplication.processEvents()
                    board = out_dir / f"tasks-board-{theme}.png"
                    window.grab().save(str(board), "PNG")
                    print(f"wrote {board}")
                    tasks_page._set_mode("list")
                if page == "gantt":
                    gantt_page = window.pages["gantt"]
                    gantt_page.set_zoom("week")
                    QApplication.processEvents()
                    timeline = out_dir / f"gantt-timeline-{theme}.png"
                    window.grab().save(str(timeline), "PNG")
                    print(f"wrote {timeline}")
                    gantt_page.set_zoom("day")
                    QApplication.processEvents()
                    day_shot = out_dir / f"gantt-day-{theme}.png"
                    window.grab().save(str(day_shot), "PNG")
                    print(f"wrote {day_shot}")
                    gantt_page.set_zoom("month")
        window.close()
        return 0
    finally:
        context.close()


if __name__ == "__main__":
    raise SystemExit(main())
