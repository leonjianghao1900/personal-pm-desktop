"""Reusable local attachment list for tasks, inbox items, and later costs."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.attachments.manager import ENTITY_LIMITS, AttachmentError, AttachmentManager


def format_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


class AttachmentsPanel(QWidget):
    changed = Signal()

    def __init__(self, attachments: AttachmentManager, parent=None):
        super().__init__(parent)
        self.attachments = attachments
        self.workspace_id: int | None = None
        self.entity_type: str | None = None
        self.entity_id: int | None = None

        self.heading = QLabel("附件")
        self.heading.setObjectName("SectionTitle")
        self.hint = QLabel("单个附件不超过 20MB。")
        self.hint.setObjectName("Muted")
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self._open_selected)

        add_btn = QPushButton("添加附件")
        add_btn.clicked.connect(self._add)
        open_btn = QPushButton("打开")
        open_btn.setObjectName("SecondaryButton")
        open_btn.clicked.connect(self._open_selected)
        delete_btn = QPushButton("删除附件")
        delete_btn.setObjectName("SecondaryButton")
        delete_btn.clicked.connect(self._delete_selected)

        buttons = QHBoxLayout()
        buttons.addWidget(add_btn)
        buttons.addWidget(open_btn)
        buttons.addWidget(delete_btn)
        buttons.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.heading)
        layout.addWidget(self.hint)
        layout.addWidget(self.list)
        layout.addLayout(buttons)

    def bind(self, workspace_id: int | None, entity_type: str | None, entity_id: int | None) -> None:
        self.workspace_id = workspace_id
        self.entity_type = entity_type
        self.entity_id = entity_id
        self.reload()

    def reload(self) -> None:
        self.list.clear()
        if self.workspace_id is None or not self.entity_type or self.entity_id is None:
            self.hint.setText("保存记录后即可添加附件。")
            return
        limit = ENTITY_LIMITS.get(self.entity_type, 0)
        rows = self.attachments.list_for_entity(self.workspace_id, self.entity_type, self.entity_id)
        self.hint.setText(f"已用 {len(rows)} / {limit}，单个附件不超过 20MB。")
        for row in rows:
            item = QListWidgetItem(f"{row['original_name']}  ({format_size(int(row['size']))})")
            item.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
            self.list.addItem(item)

    def add_file(self, path: str | Path) -> dict:
        if self.workspace_id is None or not self.entity_type or self.entity_id is None:
            raise AttachmentError("请先保存记录再添加附件")
        saved = self.attachments.save_path(
            self.workspace_id,
            self.entity_type,
            self.entity_id,
            path,
        )
        self.reload()
        self.changed.emit()
        return saved

    def _add(self) -> None:
        if self.workspace_id is None or not self.entity_type or self.entity_id is None:
            QMessageBox.information(self, "附件", "请先保存记录再添加附件")
            return
        path, _ = QFileDialog.getOpenFileName(self, "选择附件")
        if not path:
            return
        try:
            self.add_file(path)
        except AttachmentError as exc:
            QMessageBox.warning(self, "无法添加附件", str(exc))

    def _selected_id(self) -> int | None:
        item = self.list.currentItem()
        if item is None:
            return None
        return int(item.data(Qt.ItemDataRole.UserRole))

    def _open_selected(self) -> None:
        attachment_id = self._selected_id()
        if attachment_id is None or self.workspace_id is None:
            return
        row = self.attachments.repo.get(self.workspace_id, attachment_id)
        if row is None:
            QMessageBox.warning(self, "无法打开", "附件不存在")
            return
        try:
            path = self.attachments.blob_path(self.workspace_id, row["stored_path"])
        except AttachmentError as exc:
            QMessageBox.warning(self, "无法打开", str(exc))
            return
        if not path.is_file():
            QMessageBox.warning(self, "无法打开", "附件文件缺失")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _delete_selected(self) -> None:
        attachment_id = self._selected_id()
        if attachment_id is None or self.workspace_id is None:
            return
        confirm = QMessageBox.question(self, "删除附件", "确定删除该附件？本地文件也会一并删除。")
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            self.attachments.delete(self.workspace_id, attachment_id)
        except AttachmentError as exc:
            QMessageBox.warning(self, "无法删除", str(exc))
            return
        self.reload()
        self.changed.emit()
