"""Shared page spacing helpers."""

from __future__ import annotations

PAGE_MARGINS = (28, 24, 28, 28)
PAGE_SPACING = 16
DIALOG_MARGINS = (24, 20, 24, 20)


def polish_page(widget) -> None:
    layout = widget.layout()
    if layout is None:
        return
    layout.setContentsMargins(*PAGE_MARGINS)
    layout.setSpacing(PAGE_SPACING)


def polish_dialog(widget) -> None:
    layout = widget.layout()
    if layout is None:
        return
    layout.setContentsMargins(*DIALOG_MARGINS)
    layout.setSpacing(12)
    from PySide6.QtCore import QTimer

    QTimer.singleShot(0, lambda: _apply_dialog_chrome(widget))


def _apply_dialog_chrome(widget) -> None:
    from pmdesktop.platform.chrome import apply_window_chrome
    from pmdesktop.ui.theme import current_theme

    if widget is None:
        return
    try:
        apply_window_chrome(widget, current_theme())
    except RuntimeError:
        return
