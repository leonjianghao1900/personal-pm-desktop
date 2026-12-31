"""Load Lucide outline icons and tint them for the active theme."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from pmdesktop.platform.resources import bundle_roots
from pmdesktop.ui.tokens import NAV_ICONS, palette


def lucide_dir() -> Path:
    relative_candidates = (
        Path("pmdesktop") / "assets" / "icons" / "lucide",
        Path("assets") / "icons" / "lucide",
        Path(__file__).resolve().parent.parent / "assets" / "icons" / "lucide",
    )
    for candidate in relative_candidates:
        if candidate.is_dir():
            return candidate
    for root in bundle_roots():
        for relative in (
            Path("pmdesktop") / "assets" / "icons" / "lucide",
            Path("assets") / "icons" / "lucide",
        ):
            candidate = root / relative
            if candidate.is_dir():
                return candidate
    raise FileNotFoundError("lucide icon directory not found")


def lucide_svg(name: str) -> Path:
    path = lucide_dir() / f"{name}.svg"
    if not path.is_file():
        raise FileNotFoundError(f"lucide icon not found: {name}")
    return path


def tinted_pixmap(name: str, color: str, size: int = 18) -> QPixmap:
    svg = lucide_svg(name).read_text(encoding="utf-8").replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    return pixmap


def lucide_icon(name: str, color: str, size: int = 18) -> QIcon:
    icon = QIcon()
    icon.addPixmap(tinted_pixmap(name, color, size))
    return icon


def nav_icon(page_key: str, theme: str, *, selected: bool = False, size: int = 18) -> QIcon:
    colors = palette(theme)
    color = colors["accent"] if selected else colors["text_secondary"]
    return lucide_icon(NAV_ICONS[page_key], color, size)


def icon_size() -> QSize:
    return QSize(18, 18)
