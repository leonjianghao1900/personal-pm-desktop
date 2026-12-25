"""Shared enumerations and labels for business records."""

from __future__ import annotations

PROJECT_STATUSES = ("active", "archived")
TASK_STATUSES = ("todo", "progress", "delayed", "done", "cancelled")
PRIORITIES = ("low", "normal", "high", "urgent")
DEP_TYPES = ("FS", "SS", "FF", "SF")
INBOX_KINDS = ("interrupt", "idea")
INBOX_STATUSES = ("active", "completed", "archived")

PRESET_COLORS = ("#0071e3", "#34c759", "#ff9500", "#af52de", "#ff3b30", "#8e8e93")

PROJECT_STATUS_LABELS = {"active": "进行中", "archived": "已归档"}
TASK_STATUS_LABELS = {
    "todo": "未开始",
    "progress": "进行中",
    "delayed": "已延期",
    "done": "已完成",
    "cancelled": "已取消",
}
PRIORITY_LABELS = {"low": "低", "normal": "普通", "high": "高", "urgent": "紧急"}
DEP_TYPE_LABELS = {
    "FS": "完成-开始 (FS)",
    "SS": "开始-开始 (SS)",
    "FF": "完成-完成 (FF)",
    "SF": "开始-完成 (SF)",
}
INBOX_KIND_LABELS = {"interrupt": "插队", "idea": "点子"}
INBOX_STATUS_LABELS = {"active": "活跃", "completed": "已完成", "archived": "已归档"}

TASK_STATUS_COLORS = {
    "todo": "#8e8e93",
    "progress": "#0071e3",
    "delayed": "#ff9500",
    "done": "#34c759",
    "cancelled": "#af52de",
}
PRIORITY_COLORS = {
    "low": "#8e8e93",
    "normal": "#0071e3",
    "high": "#ff9500",
    "urgent": "#ff3b30",
}
