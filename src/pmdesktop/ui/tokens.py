"""Design tokens aligned with 应龙·云 (personal-pm-web) frontend."""

from __future__ import annotations

# From personal-pm-web frontend/tailwind.config.js and frontend/src/style.css
APPLE_BLUE = "#0071e3"
APPLE_GREEN = "#34c759"
APPLE_ORANGE = "#ff9500"
APPLE_RED = "#ff3b30"
APPLE_PURPLE = "#af52de"
APPLE_GRAY = "#8e8e93"

LIGHT = {
    "bg": "#f5f5f7",
    "bg_elevated": "rgba(255, 255, 255, 0.65)",
    "sidebar": "rgba(255, 255, 255, 0.65)",
    "sidebar_fallback": "#ffffff",
    "text": "#1d1d1f",
    "text_secondary": "#6b7280",
    "text_tertiary": "#9ca3af",
    "accent": APPLE_BLUE,
    "accent_hover": "#0077ed",
    "accent_pressed": "#0060c0",
    "accent_soft": "rgba(0, 113, 227, 0.15)",
    "gold": APPLE_ORANGE,
    "gold_soft": "rgba(255, 149, 0, 0.18)",
    "border": "rgba(255, 255, 255, 0.9)",
    "border_subtle": "rgba(0, 0, 0, 0.05)",
    "fill": "rgba(0, 0, 0, 0.05)",
    "fill_hover": "rgba(0, 0, 0, 0.10)",
    "danger": APPLE_RED,
    "success": APPLE_GREEN,
    "warning": APPLE_ORANGE,
    "card": "rgba(255, 255, 255, 0.65)",
    "input": "rgba(255, 255, 255, 0.70)",
    "weekend": "#6b7280",
    "today": APPLE_BLUE,
    "shadow": "rgba(0, 0, 0, 0.08)",
    "weekend_bg": "rgba(0, 113, 227, 0.05)",
    "page_fg": "#1d1d1f",
}

DARK = {
    "bg": "#0e0e10",
    "bg_elevated": "rgba(28, 28, 32, 0.72)",
    "sidebar": "rgba(28, 28, 32, 0.72)",
    "sidebar_fallback": "#1c1c20",
    "text": "#e6e6ea",
    "text_secondary": "#9ca3af",
    "text_tertiary": "#6b7280",
    "accent": APPLE_BLUE,
    "accent_hover": "#409cff",
    "accent_pressed": "#0066d6",
    "accent_soft": "rgba(0, 113, 227, 0.22)",
    "gold": APPLE_ORANGE,
    "gold_soft": "rgba(255, 149, 0, 0.22)",
    "border": "rgba(255, 255, 255, 0.08)",
    "border_subtle": "rgba(255, 255, 255, 0.10)",
    "fill": "rgba(255, 255, 255, 0.10)",
    "fill_hover": "rgba(255, 255, 255, 0.15)",
    "danger": APPLE_RED,
    "success": APPLE_GREEN,
    "warning": APPLE_ORANGE,
    "card": "rgba(28, 28, 32, 0.72)",
    "input": "rgba(255, 255, 255, 0.15)",
    "weekend": "#9ca3af",
    "today": APPLE_BLUE,
    "shadow": "rgba(0, 0, 0, 0.50)",
    "weekend_bg": "rgba(0, 113, 227, 0.08)",
    "page_fg": "#e6e6ea",
}

SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 20, "xxl": 24}
RADIUS = {"sm": 8, "md": 12, "lg": 16, "xl": 16, "pill": 999}  # rounded-lg / rounded-xl / rounded-2xl
FONT = {
    "page": 20,  # text-xl
    "section": 18,  # text-lg font-bold
    "body": 14,  # text-sm
    "caption": 12,  # text-xs
    "metric": 30,  # text-3xl
}

NAV_ICONS = {
    "dashboard": "layout-dashboard",
    "projects": "folder-kanban",
    "tasks": "list-todo",
    "gantt": "chart-gantt",
    "costs": "wallet",
    "inbox": "inbox",
    "archive": "archive",
    "settings": "settings",
    "users": "users",
    "workspaces": "building-2",
}

METRIC_ICONS = {
    "项目数": "folder-kanban",
    "进行中任务": "list-todo",
    "延期任务": "circle-alert",
    "本月支出": "wallet",
    "总支出": "wallet",
    "笔数": "list",
    "本月": "trending-up",
    "单笔最高": "circle-alert",
}

STATUS_BADGE = {
    "todo": ("未开始", "#374151", "rgba(142, 142, 147, 0.22)"),
    "progress": ("进行中", APPLE_BLUE, "rgba(0, 113, 227, 0.15)"),
    "delayed": ("延期", APPLE_ORANGE, "rgba(255, 149, 0, 0.20)"),
    "done": ("已完成", APPLE_GREEN, "rgba(52, 199, 89, 0.20)"),
    "cancelled": ("已取消", APPLE_PURPLE, "rgba(175, 82, 222, 0.15)"),
}


def palette(theme: str) -> dict[str, str]:
    return DARK if theme == "dark" else LIGHT


def qcolor(value: str):
    from PySide6.QtGui import QColor

    text = (value or "").strip()
    if text.startswith("rgba(") and text.endswith(")"):
        parts = [part.strip() for part in text[5:-1].split(",")]
        if len(parts) == 4:
            color = QColor(int(float(parts[0])), int(float(parts[1])), int(float(parts[2])))
            alpha = float(parts[3])
            color.setAlpha(int(alpha * 255) if alpha <= 1 else int(alpha))
            return color
    return QColor(text)
