"""Create / edit inbox item dialog."""

from __future__ import annotations

from PySide6.QtCore import QDateTime
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QTextEdit,
    QVBoxLayout,
)

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.domain import INBOX_KIND_LABELS, INBOX_KINDS, PRIORITIES, PRIORITY_LABELS
from pmdesktop.ui.widgets.attachments_panel import AttachmentsPanel


class InboxDialog(QDialog):
    def __init__(
        self,
        *,
        attachments: AttachmentManager,
        workspace_id: int,
        projects: list[dict],
        item: dict | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.item = item
        self.setWindowTitle("编辑收件箱" if item else "添加收件箱")
        self.resize(460, 520)

        self.kind = QComboBox()
        for value in INBOX_KINDS:
            self.kind.addItem(INBOX_KIND_LABELS[value], value)
        self.title = QLineEdit()
        self.notes = QTextEdit()
        self.notes.setAcceptRichText(False)
        self.priority = QComboBox()
        for value in PRIORITIES:
            self.priority.addItem(PRIORITY_LABELS[value], value)
        self.has_due = QCheckBox("设置截止时间")
        self.due = QDateTimeEdit()
        self.due.setCalendarPopup(True)
        self.due.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.due.setDateTime(QDateTime.currentDateTime())
        self.project = QComboBox()
        self.project.addItem("（无）", None)
        for project in projects:
            self.project.addItem(project["name"], project["id"])

        form = QFormLayout()
        form.addRow("类型", self.kind)
        form.addRow("标题", self.title)
        form.addRow("备注", self.notes)
        form.addRow("优先级", self.priority)
        form.addRow("", self.has_due)
        form.addRow("截止时间", self.due)
        form.addRow("关联项目", self.project)

        self.attachments_panel = AttachmentsPanel(attachments)
        if item:
            self.attachments_panel.bind(workspace_id, "inbox", int(item["id"]))
        else:
            self.attachments_panel.bind(None, None, None)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.attachments_panel)
        layout.addWidget(buttons)

        if item:
            self._load(item)
        else:
            index = self.priority.findData("normal")
            if index >= 0:
                self.priority.setCurrentIndex(index)

    def payload(self) -> dict:
        due = None
        if self.has_due.isChecked():
            due = self.due.dateTime().toString("yyyy-MM-ddTHH:mm:ss")
        return {
            "kind": self.kind.currentData(),
            "title": self.title.text(),
            "notes": self.notes.toPlainText(),
            "priority": self.priority.currentData(),
            "due_at": due,
            "project_id": self.project.currentData(),
        }

    def _load(self, item: dict) -> None:
        index = self.kind.findData(item.get("kind") or "idea")
        if index >= 0:
            self.kind.setCurrentIndex(index)
        self.title.setText(item.get("title") or "")
        self.notes.setPlainText(item.get("notes") or "")
        pindex = self.priority.findData(item.get("priority") or "normal")
        if pindex >= 0:
            self.priority.setCurrentIndex(pindex)
        if item.get("due_at"):
            self.has_due.setChecked(True)
            parsed = QDateTime.fromString(item["due_at"][:19], "yyyy-MM-ddTHH:mm:ss")
            if parsed.isValid():
                self.due.setDateTime(parsed)
        if item.get("project_id") is not None:
            proj = self.project.findData(item["project_id"])
            if proj >= 0:
                self.project.setCurrentIndex(proj)
