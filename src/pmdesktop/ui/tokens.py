"""Design tokens for the v1.1 light and dark themes."""

from __future__ import annotations

LIGHT = {
    "bg": "#f5f5f7",
    "bg_elevated": "#ffffff",
    "sidebar": "#ececf1",
    "sidebar_fallback": "#e8e8ed",
    "text": "#1d1d1f",
    "text_secondary": "#6e6e73",
    "text_tertiary": "#8e8e93",
    "accent": "#0071e3",
    "accent_hover": "#0077ed",
    "accent_pressed": "#0060c0",
    "accent_soft": "rgba(0, 113, 227, 0.14)",
    "border": "#d2d2d7",
    "border_subtle": "rgba(0, 0, 0, 0.06)",
    "fill": "#e8e8ed",
    "fill_hover": "#dedee3",
    "danger": "#ff3b30",
    "success": "#34c759",
    "warning": "#ff9500",
    "card": "#ffffff",
    "input": "#ffffff",
    "weekend": "#8e8e93",
    "today": "#0071e3",
    "shadow": "rgba(0, 0, 0, 0.08)",
}

DARK = {
    "bg": "#1c1c1e",
    "bg_elevated": "#2c2c2e",
    "sidebar": "#2c2c2e",
    "sidebar_fallback": "#242426",
    "text": "#f5f5f7",
    "text_secondary": "#98989d",
    "text_tertiary": "#8e8e93",
    "accent": "#0a84ff",
    "accent_hover": "#409cff",
    "accent_pressed": "#0066d6",
    "accent_soft": "rgba(10, 132, 255, 0.22)",
    "border": "#3a3a3c",
    "border_subtle": "rgba(255, 255, 255, 0.08)",
    "fill": "#3a3a3c",
    "fill_hover": "#48484a",
    "danger": "#ff453a",
    "success": "#30d158",
    "warning": "#ff9f0a",
    "card": "#2c2c2e",
    "input": "#2c2c2e",
    "weekend": "#8e8e93",
    "today": "#0a84ff",
    "shadow": "rgba(0, 0, 0, 0.45)",
}

SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32}
RADIUS = {"sm": 8, "md": 10, "lg": 14, "xl": 18, "pill": 999}
FONT = {
    "page": 28,
    "section": 17,
    "body": 13,
    "caption": 12,
    "metric": 28,
}

NAV_ICONS = {
    "dashboard": "layout-dashboard",
    "projects": "folder-kanban",
    "tasks": "list-todo",
    "gantt": "chart-gantt",
    "costs": "wallet",
    "inbox": "inbox",
    "settings": "settings",
    "users": "users",
    "workspaces": "building-2",
}


def palette(theme: str) -> dict[str, str]:
    return DARK if theme == "dark" else LIGHT


def qcolor(value: str):
    from PySide6.QtGui import QColor

    text = (value or "").strip()
    if text.startswith("rgba(") and text.endswith(")"):
        parts = [part.strip() for part in text[5:-1].split(",")]
        if len(parts) == 4:
            color = QColor(int(parts[0]), int(parts[1]), int(parts[2]))
            alpha = float(parts[3])
            color.setAlpha(int(alpha * 255) if alpha <= 1 else int(alpha))
            return color
    return QColor(text)
