"""Modal lock screen that requires the current user's password."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from pmdesktop.branding import APP_DISPLAY_NAME, load_app_icon
from pmdesktop.services.auth import AuthService
from pmdesktop.ui.layout import polish_dialog


class LockDialog(QDialog):
    def __init__(self, auth: AuthService, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.logout_requested = False
        self.setWindowTitle(f"{APP_DISPLAY_NAME} · 已锁定")
        icon = load_app_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)
        self.setModal(True)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.resize(360, 180)
        session = auth.session
        who = session.display_name if session else ""
        hint = QLabel(f"{who} 的会话已锁定，请输入密码解锁。")
        hint.setWordWrap(True)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.returnPressed.connect(self._unlock)
        unlock = QPushButton("解锁")
        unlock.clicked.connect(self._unlock)
        logout = QPushButton("切换账号 / 退出")
        logout.setObjectName("SecondaryButton")
        logout.clicked.connect(self._logout)
        buttons = QHBoxLayout()
        buttons.addWidget(logout)
        buttons.addStretch()
        buttons.addWidget(unlock)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self.password)
        layout.addLayout(buttons)
        polish_dialog(self)

    def _unlock(self) -> None:
        if not self.auth.verify_current_password(self.password.text()):
            QMessageBox.warning(self, "解锁失败", "密码不正确")
            self.password.clear()
            return
        self.accept()

    def _logout(self) -> None:
        self.logout_requested = True
        self.reject()

    def reject(self) -> None:
        if self.logout_requested:
            super().reject()
