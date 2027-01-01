"""Sidebar account chip: avatar, name, and a menu for session actions."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.ui.theme import current_theme
from pmdesktop.ui.tokens import palette


class AvatarBadge(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._letter = "?"
        self.setFixedSize(32, 32)

    def set_letter(self, text: str) -> None:
        cleaned = (text or "?").strip()
        self._letter = cleaned[0].upper() if cleaned else "?"
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        colors = palette(current_theme())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        from pmdesktop.ui.tokens import qcolor

        painter.setBrush(qcolor(colors["accent"]))
        painter.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        painter.setPen(QColor("#ffffff"))
        font = QFont(self.font())
        font.setBold(True)
        font.setPointSize(12)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._letter)
        painter.end()


class AccountMenu(QWidget):
    themeToggled = Signal()
    lockRequested = Signal()
    logoutRequested = Signal()
    workspaceChosen = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("AccountMenu")
        self._workspaces: list[tuple[str, object]] = []
        self._current_workspace = None
        self._is_admin = False

        self.avatar = AvatarBadge()
        self.user_label = QLabel()
        self.user_label.setObjectName("AccountName")
        self.user_label.setMinimumHeight(18)
        self.meta_label = QLabel()
        self.meta_label.setObjectName("AccountMeta")
        self.meta_label.setMinimumHeight(16)
        text = QVBoxLayout()
        text.setContentsMargins(0, 2, 0, 2)
        text.setSpacing(2)
        text.addWidget(self.user_label)
        text.addWidget(self.meta_label)

        self.button = QPushButton()
        self.button.setObjectName("AccountButton")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setMinimumHeight(56)
        self.button.setFixedHeight(56)
        inner = QHBoxLayout(self.button)
        inner.setContentsMargins(10, 10, 10, 10)
        inner.setSpacing(10)
        inner.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignVCenter)
        inner.addLayout(text, 1)
        self.button.clicked.connect(self._open_menu)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 4, 10)
        layout.addWidget(self.button)

        self.menu = QMenu(self)
        self.menu.setObjectName("AccountPopup")

    def set_session(
        self,
        *,
        display_name: str,
        email: str,
        workspace_name: str,
        workspaces: list[tuple[str, object]],
        current_workspace,
        is_admin: bool,
    ) -> None:
        self.avatar.set_letter(display_name or email)
        self.user_label.setText(display_name or email)
        self.meta_label.setText(workspace_name or email)
        self._workspaces = list(workspaces)
        self._current_workspace = current_workspace
        self._is_admin = is_admin
        self.button.setToolTip(f"{display_name} · {email}")

    def _open_menu(self) -> None:
        self.menu.clear()
        header = self.menu.addAction(self.user_label.text())
        header.setEnabled(False)
        email = self.button.toolTip().split(" · ")[-1] if self.button.toolTip() else ""
        if email:
            email_action = self.menu.addAction(email)
            email_action.setEnabled(False)
        self.menu.addSeparator()
        if self._is_admin:
            workspace_menu = self.menu.addMenu("切换工作区")
            for name, workspace_id in self._workspaces:
                action = workspace_menu.addAction(name)
                action.setCheckable(True)
                action.setChecked(workspace_id == self._current_workspace)
                action.triggered.connect(lambda _checked=False, wid=workspace_id: self.workspaceChosen.emit(wid))
            self.menu.addSeparator()
        theme_label = "切换到浅色主题" if current_theme() == "dark" else "切换到深色主题"
        self.menu.addAction(theme_label, self.themeToggled.emit)
        self.menu.addAction("锁屏", self.lockRequested.emit)
        self.menu.addSeparator()
        self.menu.addAction("切换账号 / 退出", self.logoutRequested.emit)
        self.menu.popup(self.button.mapToGlobal(self.button.rect().topLeft()))
