from __future__ import annotations

from PySide6.QtWidgets import QApplication

from pmdesktop.platform.resources import theme_file

_CURRENT_THEME = "light"


def current_theme() -> str:
    return _CURRENT_THEME


def system_ui_font():
    """Use the platform UI font. Never hard-code SF Pro Display."""
    from PySide6.QtGui import QFont, QFontDatabase

    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
    if font.family():
        return font
    fallback = QFont()
    fallback.setFamilies([".AppleSystemUIFont", "PingFang SC", "Segoe UI", "Noto Sans CJK SC", "sans-serif"])
    return fallback


def load_qss(theme: str) -> str:
    name = "dark.qss" if theme == "dark" else "light.qss"
    qss = theme_file(name).read_text(encoding="utf-8")
    family = system_ui_font().family().replace('"', "")
    families = [family, "PingFang SC", "Noto Sans CJK SC", "Segoe UI", "sans-serif"]
    stacked = ", ".join(f'"{item}"' if item != "sans-serif" else item for item in families if item)
    return qss.replace("{{UI_FONT}}", stacked)


def apply_theme(app: QApplication, theme: str) -> None:
    global _CURRENT_THEME
    _CURRENT_THEME = "dark" if theme == "dark" else "light"
    app.setProperty("pmTheme", _CURRENT_THEME)
    app.setFont(system_ui_font())
    app.setStyleSheet(load_qss(_CURRENT_THEME))
