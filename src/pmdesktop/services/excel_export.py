"""Export a project workbook with overview, tasks, costs, and a Gantt PNG."""

from __future__ import annotations

import io
from datetime import timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from PIL import Image, ImageDraw, ImageFont

from pmdesktop.domain import PRIORITY_LABELS, PROJECT_STATUS_LABELS, TASK_STATUS_COLORS, TASK_STATUS_LABELS
from pmdesktop.repository.business import CostRepository, ProjectRepository, TaskRepository
from pmdesktop.repository.connection import Database
from pmdesktop.services.errors import DomainError
from pmdesktop.services.gantt import flatten_tasks, parse_iso, task_span
from pmdesktop.util import month_key, today_local, utcnow

THIN = Side(style="thin", color="D0D0D0")
BORDER = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
HEADER_FILL = PatternFill("solid", fgColor="23282D")
HEADER_FONT = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Microsoft YaHei", size=10)
SHEET_NAMES = ("项目概览", "任务清单", "费用记录", "甘特图")


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    value = (hex_color or "#8e8e93").lstrip("#")
    if len(value) != 6:
        value = "8e8e93"
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _font(size: int) -> ImageFont.ImageFont:
    for candidate in (
        "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "NotoSansCJK-Regular.ttc",
        "msyh.ttc",
    ):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_gantt_png(project: dict, tasks: list[dict]) -> bytes:
    dated = [task for task in tasks if task_span(task)]
    if not dated:
        return _placeholder_png("暂无带日期的任务")

    spans = [task_span(task) for task in dated]
    min_d = min(span[0] for span in spans if span)
    max_d = max(span[1] for span in spans if span)
    min_d = min_d - timedelta(days=1)
    max_d = max_d + timedelta(days=1)
    total_days = (max_d - min_d).days + 1

    name_col_w = 200
    day_w = max(20, min(60, 1100 // max(total_days, 1)))
    width = name_col_w + day_w * total_days + 40
    row_h = 32
    header_h = 70
    height = header_h + row_h * len(dated) + 40

    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    title_font = _font(16)
    small_font = _font(11)
    day_font = _font(9)

    draw.text((20, 12), f"项目：{project.get('name') or ''}", fill="#1d1d1f", font=title_font)
    draw.text(
        (20, 38),
        f"时间范围：{min_d.isoformat()} → {max_d.isoformat()}",
        fill="#6e6e73",
        font=small_font,
    )

    grid_y = header_h - 10
    draw.rectangle([20, grid_y, width - 20, grid_y + 22], fill="#e8e8eb", outline="#d0d0d0")
    draw.text((24, grid_y + 4), "任务", fill="#1d1d1f", font=small_font)
    today = today_local()
    for offset in range(total_days):
        x = 20 + name_col_w + offset * day_w
        day = min_d + timedelta(days=offset)
        color = "#ff3b30" if day == today else "#1d1d1f"
        draw.text((x + 4, grid_y + 4), day.strftime("%m-%d"), fill=color, font=day_font)
        if day == today:
            draw.line([(x + day_w // 2, grid_y + 18), (x + day_w // 2, height - 20)], fill="#ff3b30", width=1)

    for index, task in enumerate(dated):
        y = header_h + 12 + index * row_h
        if index % 2 == 0:
            draw.rectangle([20, y, width - 20, y + row_h - 4], fill="#f8f8fa")
        draw.text((24, y + 8), str(task.get("name") or "")[:24], fill="#1d1d1f", font=small_font)
        span = task_span(task)
        assert span is not None
        start_d, end_d = span
        start_col = (start_d - min_d).days
        end_col = (end_d - min_d).days
        bar_x1 = 20 + name_col_w + start_col * day_w + 2
        bar_x2 = 20 + name_col_w + (end_col + 1) * day_w - 2
        rgb = _hex_to_rgb(TASK_STATUS_COLORS.get(task.get("status"), "#8e8e93"))
        if task.get("is_milestone"):
            cx = (bar_x1 + bar_x2) / 2
            cy = y + row_h / 2 - 2
            size = 8
            draw.polygon([(cx, cy - size), (cx + size, cy), (cx, cy + size), (cx - size, cy)], fill=rgb)
        else:
            draw.rectangle([bar_x1, y + 6, bar_x2, y + row_h - 12], fill=rgb)
            progress = max(0, min(100, int(task.get("progress") or 0)))
            if progress:
                fill_x = bar_x1 + (bar_x2 - bar_x1) * progress / 100
                overlay = tuple(max(0, channel - 40) for channel in rgb)
                draw.rectangle([bar_x1, y + 6, fill_x, y + row_h - 12], fill=overlay)

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _placeholder_png(text: str) -> bytes:
    image = Image.new("RGB", (800, 200), "white")
    draw = ImageDraw.Draw(image)
    draw.text((20, 80), text, fill="#8e8e93", font=_font(18))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _summary(project: dict, tasks: list[dict], costs: list[dict]) -> dict:
    today = today_local()
    month = month_key(today)
    total = sum(float(cost["amount"]) for cost in costs)
    this_month = sum(
        float(cost["amount"]) for cost in costs if str(cost.get("spent_at") or "")[:7] == month
    )
    progress_values = [int(task.get("progress") or 0) for task in tasks]
    avg_progress = sum(progress_values) / len(progress_values) if progress_values else 0
    return {
        "task_count": len(tasks),
        "done": sum(1 for task in tasks if task.get("status") == "done"),
        "delayed": sum(1 for task in tasks if task.get("status") == "delayed"),
        "avg_progress": avg_progress,
        "total_cost": total,
        "this_month_cost": this_month,
        "project": project,
    }


def _write_overview(workbook: Workbook, project: dict, summary: dict) -> None:
    sheet = workbook.active
    sheet.title = "项目概览"
    sheet.column_dimensions["A"].width = 16
    sheet.column_dimensions["B"].width = 70
    rows = [
        ("名称", project.get("name") or ""),
        ("颜色", project.get("color") or ""),
        ("状态", PROJECT_STATUS_LABELS.get(project.get("status"), project.get("status") or "")),
        ("开始日期", project.get("start_date") or ""),
        ("结束日期", project.get("end_date") or ""),
        ("描述", project.get("description") or ""),
        ("", ""),
        ("任务总数", summary["task_count"]),
        ("已完成", summary["done"]),
        ("延期", summary["delayed"]),
        ("平均进度", f"{summary['avg_progress']:.0f}%"),
        ("本月支出", f"¥{summary['this_month_cost']:.2f}"),
        ("总支出", f"¥{summary['total_cost']:.2f}"),
        ("", ""),
        ("导出时间", utcnow()),
    ]
    for index, (key, value) in enumerate(rows, start=1):
        cell_k = sheet.cell(index, 1, key)
        cell_v = sheet.cell(index, 2, value)
        if key:
            cell_k.font = Font(name="Microsoft YaHei", size=10, bold=True)
            cell_k.fill = PatternFill("solid", fgColor="F2F2F5")
        cell_v.font = BODY_FONT
        cell_v.alignment = Alignment(vertical="top", wrap_text=True)
        if key == "描述":
            sheet.row_dimensions[index].height = 60


def _write_tasks(workbook: Workbook, tasks: list[dict]) -> None:
    sheet = workbook.create_sheet("任务清单")
    headers = ["ID", "名称", "父任务", "状态", "优先级", "开始", "结束", "持续(天)", "进度", "里程碑", "描述"]
    widths = [6, 30, 16, 10, 8, 12, 12, 10, 8, 8, 40]
    for column, (header, width) in enumerate(zip(headers, widths), start=1):
        cell = sheet.cell(1, column, header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center")
        cell.border = BORDER
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.freeze_panes = "A2"
    by_id = {int(task["id"]): task for task in tasks}
    ordered = flatten_tasks(tasks)
    for row_index, task in enumerate(ordered, start=2):
        parent = by_id.get(task.get("parent_id")) if task.get("parent_id") else None
        start = parse_iso(task.get("start_date"))
        end = parse_iso(task.get("end_date"))
        days = ""
        if start and end:
            days = (end - start).days + 1
        indent = "  " * int(task.get("depth") or 0)
        values = [
            task["id"],
            f"{indent}{task.get('name') or ''}",
            parent["name"] if parent else "",
            TASK_STATUS_LABELS.get(task.get("status"), task.get("status") or ""),
            PRIORITY_LABELS.get(task.get("priority"), task.get("priority") or ""),
            task.get("start_date") or "",
            task.get("end_date") or "",
            days,
            f"{int(task.get('progress') or 0)}%",
            "是" if task.get("is_milestone") else "",
            task.get("description") or "",
        ]
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row_index, column, value)
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = Alignment(vertical="center", wrap_text=(column == 11))
            if column == 4 and task.get("status") in TASK_STATUS_COLORS:
                rgb = _hex_to_rgb(TASK_STATUS_COLORS[task["status"]])
                cell.font = Font(name="Microsoft YaHei", size=10, color="{:02X}{:02X}{:02X}".format(*rgb))


def _write_costs(workbook: Workbook, costs: list[dict], tasks_by_id: dict[int, dict]) -> None:
    sheet = workbook.create_sheet("费用记录")
    headers = ["ID", "名称", "类别", "金额", "日期", "关联任务", "描述"]
    widths = [6, 28, 10, 12, 12, 16, 36]
    for column, (header, width) in enumerate(zip(headers, widths), start=1):
        cell = sheet.cell(1, column, header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center")
        cell.border = BORDER
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.freeze_panes = "A2"
    total = 0.0
    for row_index, cost in enumerate(costs, start=2):
        total += float(cost["amount"])
        task = tasks_by_id.get(cost.get("task_id")) if cost.get("task_id") else None
        values = [
            cost["id"],
            cost.get("name") or "",
            cost.get("category") or "",
            float(cost["amount"]),
            str(cost.get("spent_at") or "")[:10],
            task["name"] if task else "",
            cost.get("description") or "",
        ]
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row_index, column, value)
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = Alignment(vertical="center", wrap_text=(column == 7))
            if column == 4:
                cell.number_format = "¥#,##0.00"
                cell.alignment = Alignment(horizontal="right", vertical="center")
    total_row = len(costs) + 2
    sheet.cell(total_row, 3, "合计").font = Font(name="Microsoft YaHei", size=10, bold=True)
    total_cell = sheet.cell(total_row, 4, total)
    total_cell.font = Font(name="Microsoft YaHei", size=10, bold=True)
    total_cell.number_format = "¥#,##0.00"


def _write_gantt(workbook: Workbook, tasks: list[dict], png_bytes: bytes) -> None:
    sheet = workbook.create_sheet("甘特图")
    for column, width in enumerate([6, 28, 12, 12, 10, 8], start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    headers = ["ID", "任务名", "开始", "结束", "状态", "进度"]
    for column, header in enumerate(headers, start=1):
        cell = sheet.cell(1, column, header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center")
        cell.border = BORDER
    dated = [task for task in flatten_tasks(tasks) if task_span(task)]
    for row_index, task in enumerate(dated, start=2):
        values = [
            task["id"],
            task.get("name") or "",
            task.get("start_date") or "",
            task.get("end_date") or "",
            TASK_STATUS_LABELS.get(task.get("status"), task.get("status") or ""),
            f"{int(task.get('progress') or 0)}%",
        ]
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row_index, column, value)
            cell.font = BODY_FONT
            cell.border = BORDER
    image_row = len(dated) + 4
    image = XLImage(io.BytesIO(png_bytes))
    image.width = 1100
    image.height = max(120, min(700, 32 * max(len(dated), 1) + 80))
    image.anchor = f"A{image_row}"
    sheet.add_image(image)


class ExcelExportService:
    def __init__(self, db: Database):
        self.projects = ProjectRepository(db)
        self.tasks = TaskRepository(db)
        self.costs = CostRepository(db)

    def export_project(self, workspace_id: int, project_id: int, destination: str | Path) -> Path:
        project = self.projects.get(workspace_id, project_id)
        if project is None:
            raise DomainError("项目不存在")
        tasks = self.tasks.list_for_project(workspace_id, project_id)
        costs = self.costs.list_for_project(workspace_id, project_id)
        workbook_bytes = build_project_workbook(project, tasks, costs)
        path = Path(destination)
        path.write_bytes(workbook_bytes)
        return path


def build_project_workbook(project: dict, tasks: list[dict], costs: list[dict]) -> bytes:
    workbook = Workbook()
    summary = _summary(project, tasks, costs)
    _write_overview(workbook, project, summary)
    _write_tasks(workbook, tasks)
    _write_costs(workbook, costs, {int(task["id"]): task for task in tasks})
    png_bytes = render_gantt_png(project, tasks)
    _write_gantt(workbook, tasks, png_bytes)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
