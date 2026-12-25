"""Promote an inbox item into a project task."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
)


class PromoteDialog(QDialog):
    def __init__(self, item: dict, projects: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("转正为任务")
        self.resize(380, 180)
        hint = QLabel(f"「{item.get('title') or ''}」将作为任务加入所选项目。")
        hint.setWordWrap(True)
        self.project = QComboBox()
        for project in projects:
            self.project.addItem(project["name"], project["id"])
        if item.get("project_id") is not None:
            index = self.project.findData(item["project_id"])
            if index >= 0:
                self.project.setCurrentIndex(index)
        form = QFormLayout()
        form.addRow("目标项目", self.project)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def project_id(self) -> int | None:
        data = self.project.currentData()
        return int(data) if data is not None else None
