"""Shared Excel export helper for Projects and Gantt toolbars."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from pmdesktop.services.errors import DomainError
from pmdesktop.services.workspace import WorkspaceServices


def export_project_excel(
    parent: QWidget,
    services: WorkspaceServices,
    workspace_id: int | None,
    project_id: int | None,
) -> Path | None:
    if workspace_id is None:
        QMessageBox.warning(parent, "无法导出", "当前账号没有工作区")
        return None
    if project_id is None:
        QMessageBox.information(parent, "导出 Excel", "请先选择一个项目")
        return None
    project = services.projects.get(workspace_id, project_id)
    if project is None:
        QMessageBox.warning(parent, "无法导出", "项目不存在")
        return None
    suggested = f"{project['name']}.xlsx"
    path, _ = QFileDialog.getSaveFileName(parent, "导出 Excel", suggested, "Excel (*.xlsx)")
    if not path:
        return None
    if not path.lower().endswith(".xlsx"):
        path = f"{path}.xlsx"
    try:
        return services.excel.export_project(workspace_id, project_id, path)
    except DomainError as exc:
        QMessageBox.warning(parent, "导出失败", str(exc))
        return None
