"""Ask the restoring admin to set a password that can unlock the restored instance."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from pmdesktop.services.auth import PASSWORD_MIN_LENGTH, validate_password, AuthError


class RestoreAdminPasswordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.password = ""
        self.setWindowTitle("设置恢复后的管理员密码")
        self.setModal(True)
        self.resize(420, 220)
        hint = QLabel(
            "全量恢复会重建全部账号。请设置至少 "
            f"{PASSWORD_MIN_LENGTH} 位的管理员密码，恢复完成后可用该密码立即登录。"
        )
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        self.new = QLineEdit()
        self.new.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm = QLineEdit()
        self.confirm.setEchoMode(QLineEdit.EchoMode.Password)
        form = QFormLayout()
        form.addRow("新管理员密码", self.new)
        form.addRow("确认密码", self.confirm)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _save(self) -> None:
        if self.new.text() != self.confirm.text():
            QMessageBox.warning(self, "无法恢复", "两次输入的密码不一致")
            return
        try:
            self.password = validate_password(self.new.text())
        except AuthError as exc:
            QMessageBox.warning(self, "无法恢复", str(exc))
            return
        self.accept()
