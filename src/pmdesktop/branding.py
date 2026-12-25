"""应龙桌面 product identity, window titles, and icon loading."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from pmdesktop import __version__
from pmdesktop.platform.resources import icon_file

APP_DISPLAY_NAME = "应龙桌面"
APP_DISPLAY_NAME_MIXED = "应龙桌面 (Yinglong)"
APP_DISPLAY_NAME_FULL = "应龙桌面（Yinglong）"
WEB_EDITION_NAME = "应龙·云"
WEB_EDITION_URL = "https://github.com/leonjianghao1900/personal-pm-web"
BRAND_NAME = "应龙（Yinglong）"

ICON_SIZES = (16, 32, 64, 128, 256, 512, 1024)


def apply_application_branding(app: QApplication) -> None:
    app.setApplicationName("pmdesktop")
    app.setApplicationDisplayName(APP_DISPLAY_NAME)
    icon = load_app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)


def load_app_icon() -> QIcon:
    icon = QIcon()
    try:
        icon.addFile(str(icon_file("yinglong.png")))
    except FileNotFoundError:
        pass
    for size in ICON_SIZES:
        try:
            icon.addFile(str(icon_file(f"yinglong-{size}.png")))
        except FileNotFoundError:
            continue
    return icon


def logo_pixmap(size: int = 48) -> QPixmap:
    path = icon_file("yinglong.png")
    pixmap = QPixmap(str(path))
    if pixmap.isNull():
        return pixmap
    return pixmap.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def logo_label(size: int = 48, object_name: str = "BrandLogo") -> QLabel:
    label = QLabel()
    label.setObjectName(object_name)
    label.setPixmap(logo_pixmap(size))
    label.setFixedSize(size, size)
    label.setScaledContents(False)
    return label


def brand_header(
    title: str = APP_DISPLAY_NAME,
    subtitle: str | None = None,
    *,
    logo_size: int = 48,
) -> QWidget:
    wrap = QWidget()
    layout = QHBoxLayout(wrap)
    layout.setContentsMargins(0, 0, 0, 8)
    layout.addWidget(logo_label(logo_size))
    text = QVBoxLayout()
    heading = QLabel(title)
    heading.setObjectName("BrandTitle")
    heading.setStyleSheet("font-size: 18px; font-weight: 700;")
    text.addWidget(heading)
    if subtitle:
        hint = QLabel(subtitle)
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        text.addWidget(hint)
    text.addStretch()
    layout.addLayout(text, 1)
    return wrap


def about_version_text() -> str:
    return f"版本 {__version__}"
