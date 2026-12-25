"""Task detail dialog with subtasks, dependencies, and attachments."""

from __future__ import annotations

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
)

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.domain import (
    DEP_TYPE_LABELS,
    DEP_TYPES,
    PRIORITIES,
    PRIORITY_LABELS,
    TASK_STATUS_LABELS,
    TASK_STATUSES,
)
from pmdesktop.services.errors import DomainError
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.widgets.attachments_panel import AttachmentsPanel


class TaskDialog(QDialog):
    def __init__(
        self,
        *,
        services: WorkspaceServices,
        workspace_id: int,
        project_id: int,
        task: dict | None = None,
        parent_id: int | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.services = services
        self.workspace_id = workspace_id
        self.project_id = project_id
        self.task = task
        self.saved_task: dict | None = task
        self.setWindowTitle("任务详情" if task else "新建任务")
        self.resize(560, 720)

        self.name = QLineEdit()
        self.description = QTextEdit()
        self.description.setAcceptRichText(False)
        self.status = QComboBox()
        for value in TASK_STATUSES:
            self.status.addItem(TASK_STATUS_LABELS[value], value)
        self.priority = QComboBox()
        for value in PRIORITIES:
            self.priority.addItem(PRIORITY_LABELS[value], value)
        self.start = self._date_edit()
        self.end = self._date_edit()
        self.progress = QSlider()
        self.progress.setOrientation(Qt.Orientation.Horizontal)
        self.progress.setRange(0, 100)
        self.progress_spin = QSpinBox()
        self.progress_spin.setRange(0, 100)
        self.progress.valueChanged.connect(self.progress_spin.setValue)
        self.progress_spin.valueChanged.connect(self.progress.setValue)
        self.sort_order = QSpinBox()
        self.sort_order.setRange(0, 9999)
        self.milestone = QCheckBox("里程碑")
        self.parent_task = QComboBox()

        progress_row = QHBoxLayout()
        progress_row.addWidget(self.progress, 1)
        progress_row.addWidget(self.progress_spin)

        form = QFormLayout()
        form.addRow("名称", self.name)
        form.addRow("描述", self.description)
        form.addRow("状态", self.status)
        form.addRow("优先级", self.priority)
        form.addRow("开始日期", self.start)
        form.addRow("结束日期", self.end)
        form.addRow("进度", progress_row)
        form.addRow("排序", self.sort_order)
        form.addRow("父任务", self.parent_task)
        form.addRow("", self.milestone)

        actions = QHBoxLayout()
        self.done_btn = QPushButton("标记完成")
        self.done_btn.clicked.connect(self._mark_done)
        self.reset_btn = QPushButton("重置进度")
        self.reset_btn.setObjectName("SecondaryButton")
        self.reset_btn.clicked.connect(self._reset_progress)
        self.subtask_btn = QPushButton("添加子任务")
        self.subtask_btn.setObjectName("SecondaryButton")
        self.subtask_btn.clicked.connect(self._add_subtask)
        self.delete_btn = QPushButton("删除任务")
        self.delete_btn.setObjectName("SecondaryButton")
        self.delete_btn.clicked.connect(self._delete)
        for button in (self.done_btn, self.reset_btn, self.subtask_btn, self.delete_btn):
            actions.addWidget(button)
        actions.addStretch()

        dep_title = QLabel("前置依赖")
        dep_title.setObjectName("SectionTitle")
        self.dep_list = QListWidget()
        self.dep_pred = QComboBox()
        self.dep_type = QComboBox()
        for value in DEP_TYPES:
            self.dep_type.addItem(DEP_TYPE_LABELS[value], value)
        add_dep = QPushButton("添加依赖")
        add_dep.clicked.connect(self._add_dependency)
        remove_dep = QPushButton("移除依赖")
        remove_dep.setObjectName("SecondaryButton")
        remove_dep.clicked.connect(self._remove_dependency)
        dep_row = QHBoxLayout()
        dep_row.addWidget(self.dep_pred, 1)
        dep_row.addWidget(self.dep_type)
        dep_row.addWidget(add_dep)
        dep_row.addWidget(remove_dep)

        self.attachments_panel = AttachmentsPanel(services.attachments)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(actions)
        layout.addWidget(dep_title)
        layout.addWidget(self.dep_list)
        layout.addLayout(dep_row)
        layout.addWidget(self.attachments_panel)
        layout.addWidget(buttons)

        self._fill_parent_choices(parent_id)
        if task:
            self._load(task)
            self._bind_existing(task)
        else:
            today = QDate.currentDate()
            self.start.setDate(today)
            self.end.setDate(today)
            self._set_actions_enabled(False)
            self.attachments_panel.bind(None, None, None)

    @staticmethod
    def _date_edit() -> QDateEdit:
        widget = QDateEdit()
        widget.setCalendarPopup(True)
        widget.setDisplayFormat("yyyy-MM-dd")
        widget.setSpecialValueText("未设置")
        widget.setMinimumDate(QDate(1970, 1, 1))
        return widget

    def payload(self) -> dict:
        start = self.start.date()
        end = self.end.date()
        return {
            "name": self.name.text(),
            "description": self.description.toPlainText(),
            "status": self.status.currentData(),
            "priority": self.priority.currentData(),
            "start_date": None if start == self.start.minimumDate() else start.toString("yyyy-MM-dd"),
            "end_date": None if end == self.end.minimumDate() else end.toString("yyyy-MM-dd"),
            "progress": self.progress_spin.value(),
            "sort_order": self.sort_order.value(),
            "is_milestone": self.milestone.isChecked(),
            "parent_id": self.parent_task.currentData(),
        }

    def _fill_parent_choices(self, preferred_parent: int | None) -> None:
        self.parent_task.clear()
        self.parent_task.addItem("（无）", None)
        current_id = int(self.task["id"]) if self.task else None
        for row in self.services.tasks.list(self.workspace_id, self.project_id):
            if current_id is not None and int(row["id"]) == current_id:
                continue
            self.parent_task.addItem(row["name"], row["id"])
        if preferred_parent is not None:
            index = self.parent_task.findData(preferred_parent)
            if index >= 0:
                self.parent_task.setCurrentIndex(index)

    def _load(self, task: dict) -> None:
        self.name.setText(task.get("name") or "")
        self.description.setPlainText(task.get("description") or "")
        sindex = self.status.findData(task.get("status") or "todo")
        if sindex >= 0:
            self.status.setCurrentIndex(sindex)
        pindex = self.priority.findData(task.get("priority") or "normal")
        if pindex >= 0:
            self.priority.setCurrentIndex(pindex)
        self._set_date(self.start, task.get("start_date"))
        self._set_date(self.end, task.get("end_date"))
        self.progress_spin.setValue(int(task.get("progress") or 0))
        self.sort_order.setValue(int(task.get("sort_order") or 0))
        self.milestone.setChecked(bool(task.get("is_milestone")))
        if task.get("parent_id") is not None:
            index = self.parent_task.findData(task["parent_id"])
            if index >= 0:
                self.parent_task.setCurrentIndex(index)

    def _bind_existing(self, task: dict) -> None:
        self.task = task
        self.saved_task = task
        self._set_actions_enabled(True)
        self.attachments_panel.bind(self.workspace_id, "task", int(task["id"]))
        self._reload_dependencies()

    def _set_actions_enabled(self, enabled: bool) -> None:
        for widget in (
            self.done_btn,
            self.reset_btn,
            self.subtask_btn,
            self.delete_btn,
            self.dep_pred,
            self.dep_type,
            self.dep_list,
        ):
            widget.setEnabled(enabled)

    def _reload_dependencies(self) -> None:
        self.dep_list.clear()
        self.dep_pred.clear()
        if not self.task:
            return
        current_id = int(self.task["id"])
        for row in self.services.tasks.list(self.workspace_id, self.project_id):
            if int(row["id"]) == current_id:
                continue
            self.dep_pred.addItem(row["name"], row["id"])
        for dep in self.services.dependencies.list_predecessors(self.workspace_id, current_id):
            label = f"{dep.get('predecessor_name') or dep['predecessor_id']} · {dep['dep_type']}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, int(dep["id"]))
            self.dep_list.addItem(item)

    def _save(self) -> None:
        try:
            if self.task is None:
                saved = self.services.tasks.create(self.workspace_id, self.project_id, self.payload())
                self._bind_existing(saved)
                self.setWindowTitle("任务详情")
                return
            saved = self.services.tasks.update(self.workspace_id, int(self.task["id"]), self.payload())
            self.saved_task = saved
            self.task = saved
        except DomainError as exc:
            QMessageBox.warning(self, "无法保存任务", str(exc))
            return
        self.accept()

    def _mark_done(self) -> None:
        if not self.task:
            return
        try:
            saved = self.services.tasks.mark_done(self.workspace_id, int(self.task["id"]))
        except DomainError as exc:
            QMessageBox.warning(self, "无法标记完成", str(exc))
            return
        self._load(saved)
        self.saved_task = saved
        self.task = saved

    def _reset_progress(self) -> None:
        if not self.task:
            return
        try:
            saved = self.services.tasks.reset_progress(self.workspace_id, int(self.task["id"]))
        except DomainError as exc:
            QMessageBox.warning(self, "无法重置进度", str(exc))
            return
        self.progress_spin.setValue(0)
        self.saved_task = saved
        self.task = saved

    def _add_subtask(self) -> None:
        if not self.task:
            return
        dialog = TaskDialog(
            services=self.services,
            workspace_id=self.workspace_id,
            project_id=self.project_id,
            parent_id=int(self.task["id"]),
            parent=self,
        )
        dialog.exec()

    def _delete(self) -> None:
        if not self.task:
            return
        confirm = QMessageBox.question(self, "删除任务", "删除任务会同时删除其子任务和附件，确认？")
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            self.services.tasks.delete(self.workspace_id, int(self.task["id"]))
        except DomainError as exc:
            QMessageBox.warning(self, "无法删除任务", str(exc))
            return
        self.saved_task = None
        self.done(2)

    def _add_dependency(self) -> None:
        if not self.task or self.dep_pred.currentData() is None:
            return
        try:
            self.services.dependencies.add(
                self.workspace_id,
                int(self.task["id"]),
                int(self.dep_pred.currentData()),
                self.dep_type.currentData() or "FS",
            )
        except DomainError as exc:
            QMessageBox.warning(self, "无法添加依赖", str(exc))
            return
        self._reload_dependencies()

    def _remove_dependency(self) -> None:
        item = self.dep_list.currentItem()
        if item is None:
            return
        try:
            self.services.dependencies.delete(self.workspace_id, int(item.data(Qt.ItemDataRole.UserRole)))
        except DomainError as exc:
            QMessageBox.warning(self, "无法移除依赖", str(exc))
            return
        self._reload_dependencies()

    @staticmethod
    def _set_date(widget: QDateEdit, value: str | None) -> None:
        if not value:
            widget.setDate(widget.minimumDate())
            return
        parsed = QDate.fromString(value[:10], "yyyy-MM-dd")
        widget.setDate(parsed if parsed.isValid() else widget.minimumDate())
