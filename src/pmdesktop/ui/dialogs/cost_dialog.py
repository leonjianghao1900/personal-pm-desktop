"""Create / edit cost dialog with optional task link and attachments."""

from __future__ import annotations

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QTextEdit,
    QVBoxLayout,
)

from pmdesktop.services.errors import DomainError
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.widgets.attachments_panel import AttachmentsPanel


class CostDialog(QDialog):
    def __init__(
        self,
        *,
        services: WorkspaceServices,
        workspace_id: int,
        cost: dict | None = None,
        default_project_id: int | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.services = services
        self.workspace_id = workspace_id
        self.cost = cost
        self.saved_cost: dict | None = cost
        self.setWindowTitle("编辑费用" if cost else "记一笔")
        self.resize(520, 640)

        self.project = QComboBox()
        self.project.currentIndexChanged.connect(self._reload_tasks)
        self.name = QLineEdit()
        self.category = QComboBox()
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0.01, 1_000_000_000)
        self.amount.setDecimals(2)
        self.amount.setValue(0.01)
        self.spent_at = QDateEdit()
        self.spent_at.setCalendarPopup(True)
        self.spent_at.setDisplayFormat("yyyy-MM-dd")
        self.spent_at.setDate(QDate.currentDate())
        self.task = QComboBox()
        self.description = QTextEdit()
        self.description.setAcceptRichText(False)
        self.attachments_panel = AttachmentsPanel(services.attachments)

        form = QFormLayout()
        form.addRow("项目", self.project)
        form.addRow("名称", self.name)
        form.addRow("类别", self.category)
        form.addRow("金额", self.amount)
        form.addRow("日期", self.spent_at)
        form.addRow("关联任务", self.task)
        form.addRow("说明", self.description)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.attachments_panel)
        layout.addWidget(buttons)

        self._fill_projects(default_project_id)
        self._fill_categories()
        if cost:
            self._load(cost)
            self.attachments_panel.bind(workspace_id, "cost", int(cost["id"]))
        else:
            self.attachments_panel.bind(None, None, None)

    def payload(self) -> dict:
        return {
            "project_id": self.project.currentData(),
            "name": self.name.text(),
            "category": self.category.currentData() or self.category.currentText(),
            "amount": self.amount.value(),
            "spent_at": self.spent_at.date().toString("yyyy-MM-dd"),
            "task_id": self.task.currentData(),
            "description": self.description.toPlainText(),
        }

    def _fill_projects(self, preferred: int | None) -> None:
        self.project.blockSignals(True)
        self.project.clear()
        for row in self.services.projects.list_active(self.workspace_id):
            self.project.addItem(row["name"], row["id"])
        if preferred is not None:
            index = self.project.findData(preferred)
            if index >= 0:
                self.project.setCurrentIndex(index)
        self.project.blockSignals(False)
        self._reload_tasks()

    def _fill_categories(self) -> None:
        self.category.clear()
        for row in self.services.categories.list(self.workspace_id):
            self.category.addItem(row["name"], row["name"])

    def _reload_tasks(self) -> None:
        current = self.task.currentData()
        self.task.clear()
        self.task.addItem("（不关联任务）", None)
        project_id = self.project.currentData()
        if project_id is None:
            return
        for row in self.services.tasks.list(self.workspace_id, int(project_id)):
            self.task.addItem(row["name"], row["id"])
        if current is not None:
            index = self.task.findData(current)
            if index >= 0:
                self.task.setCurrentIndex(index)

    def _load(self, cost: dict) -> None:
        index = self.project.findData(cost.get("project_id"))
        if index >= 0:
            self.project.setCurrentIndex(index)
        self.name.setText(cost.get("name") or "")
        cat_index = self.category.findData(cost.get("category"))
        if cat_index >= 0:
            self.category.setCurrentIndex(cat_index)
        self.amount.setValue(float(cost.get("amount") or 0.01))
        spent = QDate.fromString(str(cost.get("spent_at") or "")[:10], "yyyy-MM-dd")
        if spent.isValid():
            self.spent_at.setDate(spent)
        self._reload_tasks()
        if cost.get("task_id") is not None:
            task_index = self.task.findData(cost["task_id"])
            if task_index >= 0:
                self.task.setCurrentIndex(task_index)
        self.description.setPlainText(cost.get("description") or "")

    def _save(self) -> None:
        try:
            if self.cost is None:
                saved = self.services.costs.create(self.workspace_id, self.payload())
                self.cost = saved
                self.saved_cost = saved
                self.setWindowTitle("编辑费用")
                self.attachments_panel.bind(self.workspace_id, "cost", int(saved["id"]))
                return
            saved = self.services.costs.update(self.workspace_id, int(self.cost["id"]), self.payload())
            self.saved_cost = saved
            self.cost = saved
        except DomainError as exc:
            QMessageBox.warning(self, "无法保存费用", str(exc))
            return
        self.accept()
