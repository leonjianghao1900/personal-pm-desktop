"""Create / edit project dialog with a preset color palette."""

from __future__ import annotations

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from pmdesktop.domain import PRESET_COLORS, PROJECT_STATUS_LABELS, PROJECT_STATUSES


class ColorSwatch(QPushButton):
    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self.color = color
        self.setCheckable(True)
        self.setFixedSize(28, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"QPushButton {{ background: {color}; border: 2px solid transparent; border-radius: 14px; }}"
            f"QPushButton:checked {{ border: 2px solid #1d1d1f; }}"
        )


class ProjectDialog(QDialog):
    def __init__(self, project: dict | None = None, parent=None):
        super().__init__(parent)
        self.project = project
        self.archive_requested = False
        self.setWindowTitle("编辑项目" if project else "新建项目")
        self.resize(420, 420)

        self.name = QLineEdit()
        self.description = QTextEdit()
        self.description.setAcceptRichText(False)
        self.start = QDateEdit()
        self.start.setCalendarPopup(True)
        self.start.setDisplayFormat("yyyy-MM-dd")
        self.start.setSpecialValueText("未设置")
        self.start.setMinimumDate(QDate(1970, 1, 1))
        self.end = QDateEdit()
        self.end.setCalendarPopup(True)
        self.end.setDisplayFormat("yyyy-MM-dd")
        self.end.setSpecialValueText("未设置")
        self.end.setMinimumDate(QDate(1970, 1, 1))
        self.status = QComboBox()
        for value in PROJECT_STATUSES:
            self.status.addItem(PROJECT_STATUS_LABELS[value], value)

        self.color_group = QButtonGroup(self)
        self.color_group.setExclusive(True)
        palette = QHBoxLayout()
        self._swatches: list[ColorSwatch] = []
        for color in PRESET_COLORS:
            swatch = ColorSwatch(color)
            self.color_group.addButton(swatch)
            self._swatches.append(swatch)
            palette.addWidget(swatch)
        palette.addStretch()
        self._swatches[0].setChecked(True)

        form = QFormLayout()
        form.addRow("名称", self.name)
        form.addRow("颜色", palette)
        form.addRow("开始日期", self.start)
        form.addRow("结束日期", self.end)
        form.addRow("状态", self.status)
        form.addRow("描述", self.description)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        if project and (project.get("status") or "active") != "archived":
            archive = QPushButton("归档")
            archive.setObjectName("SecondaryButton")
            archive.clicked.connect(self._request_archive)
            layout.addWidget(archive)
        layout.addWidget(buttons)

        if project:
            self._load(project)
        else:
            today = QDate.currentDate()
            self.start.setDate(today)
            self.end.setDate(today)

    def _request_archive(self) -> None:
        self.archive_requested = True
        self.accept()

    def selected_color(self) -> str:
        for swatch in self._swatches:
            if swatch.isChecked():
                return swatch.color
        return PRESET_COLORS[0]

    def payload(self) -> dict:
        start = self.start.date()
        end = self.end.date()
        return {
            "name": self.name.text(),
            "color": self.selected_color(),
            "description": self.description.toPlainText(),
            "start_date": None if start == self.start.minimumDate() else start.toString("yyyy-MM-dd"),
            "end_date": None if end == self.end.minimumDate() else end.toString("yyyy-MM-dd"),
            "status": self.status.currentData(),
        }

    def _load(self, project: dict) -> None:
        self.name.setText(project.get("name") or "")
        self.description.setPlainText(project.get("description") or "")
        color = project.get("color") or PRESET_COLORS[0]
        matched = False
        for swatch in self._swatches:
            checked = swatch.color.lower() == str(color).lower()
            swatch.setChecked(checked)
            matched = matched or checked
        if not matched:
            self._swatches[0].setChecked(True)
        self._set_date(self.start, project.get("start_date"))
        self._set_date(self.end, project.get("end_date"))
        index = self.status.findData(project.get("status") or "active")
        if index >= 0:
            self.status.setCurrentIndex(index)

    @staticmethod
    def _set_date(widget: QDateEdit, value: str | None) -> None:
        if not value:
            widget.setDate(widget.minimumDate())
            return
        parsed = QDate.fromString(value[:10], "yyyy-MM-dd")
        widget.setDate(parsed if parsed.isValid() else widget.minimumDate())
