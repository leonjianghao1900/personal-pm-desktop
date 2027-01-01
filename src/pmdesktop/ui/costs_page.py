"""Costs view: summary cards, charts, project filter, and expense table."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.services.errors import DomainError
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.dialogs.cost_dialog import CostDialog
from pmdesktop.ui.layout import polish_page
from pmdesktop.ui.widgets.expense_chart import ExpenseBarChart
from pmdesktop.ui.widgets.metric_card import MetricCard
from pmdesktop.ui.widgets.pie_chart import CategoryPieChart

COLUMNS = ["日期", "名称", "类别", "说明", "项目", "任务", "附件", "金额"]


class CostsPage(QWidget):
    dataChanged = Signal()

    def __init__(self, services: WorkspaceServices, parent=None):
        super().__init__(parent)
        self.services = services
        self.workspace_id: int | None = None

        heading = QLabel("费用记录")
        heading.setObjectName("PageTitle")
        subtitle = QLabel("记录每一笔支出，按项目 / 类别 / 月份统计")
        subtitle.setObjectName("PageSubtitle")
        self.card_total = MetricCard("总支出")
        self.card_count = MetricCard("笔数")
        self.card_month = MetricCard("本月")
        self.card_max = MetricCard("单笔最高")
        cards = QHBoxLayout()
        for card in (self.card_total, self.card_count, self.card_month, self.card_max):
            cards.addWidget(card)

        self.project_filter = QComboBox()
        self.project_filter.currentIndexChanged.connect(self._reload_body)
        create = QPushButton("记一笔")
        create.clicked.connect(self._create)
        edit = QPushButton("编辑")
        edit.setObjectName("SecondaryButton")
        edit.clicked.connect(self._edit)
        delete = QPushButton("删除")
        delete.setObjectName("SecondaryButton")
        delete.clicked.connect(self._delete)
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("项目"))
        toolbar.addWidget(self.project_filter, 1)
        toolbar.addWidget(create)
        toolbar.addWidget(edit)
        toolbar.addWidget(delete)

        self.pie = CategoryPieChart()
        self.trend = ExpenseBarChart()
        self.trend.set_empty_text("还没有费用记录")
        charts = QHBoxLayout()
        charts.addWidget(self.pie, 1)
        charts.addWidget(self.trend, 1)

        self.model = QStandardItemModel(0, len(COLUMNS))
        self.model.setHorizontalHeaderLabels(COLUMNS)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(lambda *_: self._edit())

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(subtitle)
        layout.addLayout(cards)
        layout.addLayout(toolbar)
        layout.addLayout(charts)
        layout.addWidget(self.table, 1)
        polish_page(self)

    def apply_theme(self, theme: str) -> None:
        if theme == "dark":
            self.trend.set_theme_colors(bar="#0071e3", axis="#9ca3af", text="#e6e6ea")
            self.pie.set_theme_colors(text="#e6e6ea", muted="#9ca3af")
        else:
            self.trend.set_theme_colors(bar="#0071e3", axis="#8e8e93", text="#1d1d1f")
            self.pie.set_theme_colors(text="#1d1d1f", muted="#8e8e93")
        for card in (self.card_total, self.card_count, self.card_month, self.card_max):
            card.refresh_theme()

    def reload(self, workspace_id: int | None) -> None:
        self.workspace_id = workspace_id
        current = self.project_filter.currentData()
        self.project_filter.blockSignals(True)
        self.project_filter.clear()
        self.project_filter.addItem("全部项目", None)
        if workspace_id is not None:
            for project in self.services.projects.list_active(workspace_id):
                self.project_filter.addItem(project["name"], project["id"])
            archived = self.services.projects.list_archived(workspace_id)
            if archived:
                self.project_filter.insertSeparator(self.project_filter.count())
                for project in archived:
                    self.project_filter.addItem(f"已归档 · {project['name']}", project["id"])
        if current is not None:
            index = self.project_filter.findData(current)
            if index >= 0:
                self.project_filter.setCurrentIndex(index)
        self.project_filter.blockSignals(False)
        self._reload_body()

    def selected_cost_id(self) -> int | None:
        index = self.table.currentIndex()
        if not index.isValid():
            return None
        item = self.model.item(index.row(), 0)
        if item is None:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        return int(data) if data is not None else None

    def _reload_body(self) -> None:
        self.model.removeRows(0, self.model.rowCount())
        if self.workspace_id is None:
            self.card_total.set_value("—")
            self.card_count.set_value("—")
            self.card_month.set_value("—")
            self.card_max.set_value("—")
            self.pie.set_data([])
            self.trend.set_data([])
            return
        project_id = self.project_filter.currentData()
        try:
            rows = self.services.costs.list(self.workspace_id, project_id)
            summary = self.services.costs.summary(self.workspace_id, project_id)
        except DomainError:
            rows = []
            summary = {"total": 0, "count": 0, "this_month": 0, "max_amount": 0, "by_category": [], "by_month": []}
        self.card_total.set_value(f"¥{summary['total']:.2f}")
        self.card_count.set_value(str(summary["count"]))
        self.card_month.set_value(f"¥{summary['this_month']:.2f}")
        self.card_max.set_value(f"¥{summary['max_amount']:.2f}")
        self.pie.set_data(summary["by_category"])
        self.trend.set_data(summary["by_month"])
        self.model.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = [
                str(row.get("spent_at") or "")[:10],
                row.get("name") or "",
                row.get("category") or "",
                row.get("description") or "",
                row.get("project_name") or "",
                row.get("task_name") or "",
                str(row.get("attachment_count") or 0),
                f"¥{float(row.get('amount') or 0):.2f}",
            ]
            for column, value in enumerate(values):
                item = QStandardItem(value)
                item.setData(int(row["id"]), Qt.ItemDataRole.UserRole)
                self.model.setItem(index, column, item)

    def _require_workspace(self) -> int | None:
        if self.workspace_id is None:
            QMessageBox.warning(self, "无法操作", "当前账号没有工作区")
            return None
        return self.workspace_id

    def _create(self) -> None:
        workspace_id = self._require_workspace()
        if workspace_id is None:
            return
        if not self.services.projects.list_active(workspace_id):
            QMessageBox.information(self, "费用", "请先创建项目")
            return
        dialog = CostDialog(
            services=self.services,
            workspace_id=workspace_id,
            default_project_id=self.project_filter.currentData(),
            parent=self,
        )
        dialog.exec()
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _edit(self) -> None:
        workspace_id = self._require_workspace()
        cost_id = self.selected_cost_id()
        if workspace_id is None or cost_id is None:
            return
        cost = self.services.costs.get(workspace_id, cost_id)
        if cost is None:
            QMessageBox.warning(self, "无法编辑", "费用不存在")
            return
        dialog = CostDialog(
            services=self.services,
            workspace_id=workspace_id,
            cost=cost,
            parent=self,
        )
        dialog.exec()
        self.reload(workspace_id)
        self.dataChanged.emit()

    def _delete(self) -> None:
        workspace_id = self._require_workspace()
        cost_id = self.selected_cost_id()
        if workspace_id is None or cost_id is None:
            return
        confirm = QMessageBox.question(self, "删除费用", "删除费用会同时删除本地附件，确认？")
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            self.services.costs.delete(workspace_id, cost_id)
        except DomainError as exc:
            QMessageBox.warning(self, "无法删除费用", str(exc))
            return
        self.reload(workspace_id)
        self.dataChanged.emit()
