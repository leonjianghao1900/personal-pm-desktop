"""Native Gantt chart: task tree synced with a QGraphicsView timeline."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from pmdesktop.domain import TASK_STATUS_COLORS, TASK_STATUS_LABELS
from pmdesktop.services.errors import DomainError
from pmdesktop.services.gantt import (
    HEADER_HEIGHT,
    ROW_HEIGHT,
    apply_drag,
    fitted_day_px,
    parse_iso,
    px_per_day,
    tasks_on_day,
)
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.dialogs.task_dialog import TaskDialog
from pmdesktop.ui.export_excel import export_project_excel
from pmdesktop.ui.layout import polish_page
from pmdesktop.ui.theme import current_theme
from pmdesktop.ui.tokens import palette, qcolor
from pmdesktop.ui.widgets.badge_delegate import ROLE_STATUS, BadgeDelegate
from pmdesktop.util import today_local

ZOOM_LABELS = (("day", "日"), ("week", "周"), ("month", "月"))


def _project_dot_icon(color: str) -> QIcon:
    pixmap = QPixmap(12, 12)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color or "#0071e3"))
    painter.drawEllipse(1, 1, 10, 10)
    painter.end()
    return QIcon(pixmap)


class ProjectSwitcher(QPushButton):
    """Compact project picker with a color dot, matching the web toolbar."""

    projectChosen = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ProjectSwitcher")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._projects: list[dict] = []
        self._current_id = None
        self.clicked.connect(self._open_menu)

    def currentData(self):  # noqa: N802
        return self._current_id

    def set_projects(self, projects: list[dict], preferred=None) -> None:
        self._projects = list(projects)
        ids = [project.get("id") for project in self._projects]
        if preferred in ids:
            self._current_id = preferred
        elif self._current_id in ids:
            pass
        else:
            self._current_id = ids[0] if ids else None
        self._refresh()

    def _current(self) -> dict | None:
        for project in self._projects:
            if project.get("id") == self._current_id:
                return project
        return None

    def _refresh(self) -> None:
        project = self._current()
        if project is None:
            self.setText("选择项目")
            self.setIcon(QIcon())
            return
        self.setIcon(_project_dot_icon(str(project.get("color") or "#0071e3")))
        self.setText(f"{project.get('name') or '未命名'}  ▾")

    def _open_menu(self) -> None:
        menu = QMenu(self)
        for project in self._projects:
            action = menu.addAction(_project_dot_icon(str(project.get("color") or "#0071e3")), str(project.get("name") or ""))
            action.setCheckable(True)
            action.setChecked(project.get("id") == self._current_id)
            action.triggered.connect(lambda _checked=False, pid=project.get("id"): self._choose(pid))
        menu.popup(self.mapToGlobal(self.rect().bottomLeft()))

    def _choose(self, project_id) -> None:
        if project_id == self._current_id:
            return
        self._current_id = project_id
        self._refresh()
        self.projectChosen.emit(project_id)


class _GanttView(QGraphicsView):
    def __init__(self, scene: QGraphicsScene, page: "GanttPage"):
        super().__init__(scene)
        self.page = page

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.page.zoom == "month":
            item = self.itemAt(event.pos())
            if item is not None:
                task_id = item.data(0)
                if task_id:
                    self.page.open_task(int(task_id))
                    return
        super().mousePressEvent(event)


class TaskBarItem(QGraphicsItem):
    def __init__(self, geom: dict, page: "GanttPage"):
        super().__init__()
        self.geom = geom
        self.page = page
        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self._mode: str | None = None
        self._origin_x = 0.0
        self._origin_geom = dict(geom)

    def boundingRect(self) -> QRectF:  # noqa: N802
        if self.geom.get("milestone"):
            size = 10
            cx = self.geom["x"] + self.geom["width"] / 2
            cy = self.geom["y"] + self.geom["height"] / 2
            return QRectF(cx - size - 2, cy - size - 2, size * 2 + 220, size * 2 + 4)
        return QRectF(self.geom["x"], self.geom["y"], self.geom["width"] + 220, self.geom["height"])

    def paint(self, painter: QPainter, option, widget=None) -> None:  # noqa: N802
        del option, widget
        color = QColor(TASK_STATUS_COLORS.get(self.geom.get("status"), "#8e8e93"))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scene = self.scene()
        if scene is not None:
            painter.setClipRect(scene.sceneRect())
        name = self.geom.get("name") or ""
        colors = palette(self.page._theme)
        if self.geom.get("milestone"):
            size = 9
            cx = self.geom["x"] + max(self.geom["width"], 12) / 2
            cy = self.geom["y"] + self.geom["height"] / 2
            painter.setBrush(QBrush(color))
            painter.setPen(QPen(color.darker(120), 1))
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(cx, cy - size),
                        QPointF(cx + size, cy),
                        QPointF(cx, cy + size),
                        QPointF(cx - size, cy),
                    ]
                )
            )
            painter.setPen(QPen(qcolor(colors["text"])))
            painter.drawText(
                QRectF(cx + size + 6, self.geom["y"], 200, self.geom["height"]),
                Qt.AlignmentFlag.AlignVCenter,
                name,
            )
            return
        rect = QRectF(self.geom["x"], self.geom["y"], self.geom["width"], self.geom["height"])
        path = QPainterPath()
        path.addRoundedRect(rect, 11, 11)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(color))
        painter.drawPath(path)
        progress = max(0, min(100, int(self.geom.get("progress") or 0)))
        if progress:
            painter.save()
            painter.setClipPath(path, Qt.ClipOperation.IntersectClip)
            fill = QRectF(rect)
            fill.setWidth(max(rect.width() * progress / 100, 2))
            painter.setBrush(QBrush(color.darker(135)))
            painter.drawRect(fill)
            painter.restore()
            if scene is not None:
                painter.setClipRect(scene.sceneRect())
        font = QFont(painter.font())
        font.setPointSize(10)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        if metrics.horizontalAdvance(name) <= rect.width() - 12:
            painter.setPen(QPen(QColor("#ffffff")))
            painter.drawText(rect.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, name)
        else:
            painter.setPen(QPen(qcolor(colors["text"])))
            painter.drawText(
                QRectF(rect.right() + 6, rect.top(), 200, rect.height()),
                Qt.AlignmentFlag.AlignVCenter,
                name,
            )

    def hoverMoveEvent(self, event) -> None:  # noqa: N802
        if self.geom.get("milestone"):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            return
        x = event.pos().x()
        if abs(x - self.geom["x"]) <= 6 or abs(x - (self.geom["x"] + self.geom["width"])) <= 6:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if getattr(self.page, "read_only", False):
            self._mode = "click"
            event.accept()
            return
        self._origin_x = event.scenePos().x()
        self._origin_geom = dict(self.geom)
        x = event.pos().x()
        if self.geom.get("milestone"):
            self._mode = "click"
        elif abs(x - self.geom["x"]) <= 6:
            self._mode = "start"
        elif abs(x - (self.geom["x"] + self.geom["width"])) <= 6:
            self._mode = "end"
        else:
            self._mode = "move"
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._mode in (None, "click"):
            return
        delta_px = event.scenePos().x() - self._origin_x
        day_px = max(self.page.day_px, 1)
        delta_days = int(round(delta_px / day_px))
        start = parse_iso(self._origin_geom["start"])
        end = parse_iso(self._origin_geom["end"])
        if start is None or end is None:
            return
        new_start, new_end = apply_drag(start, end, self._mode, delta_days)
        range_start = parse_iso(self.page.layout_data.get("range_start"))
        if range_start is None:
            return
        self.geom["start"] = new_start.isoformat()
        self.geom["end"] = new_end.isoformat()
        self.geom["x"] = (new_start - range_start).days * day_px + 2
        self.geom["width"] = max(((new_end - new_start).days + 1) * day_px - 4, 8)
        self.prepareGeometryChange()
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        moved = abs(event.scenePos().x() - self._origin_x) > 3
        mode = self._mode
        self._mode = None
        if mode == "click" or not moved:
            self.page.open_task(int(self.geom["task_id"]))
            return
        self.page.persist_bar(self.geom)


class GanttPage(QWidget):
    dataChanged = Signal()

    def __init__(self, services: WorkspaceServices, parent=None, *, read_only: bool = False):
        super().__init__(parent)
        self.services = services
        self.read_only = read_only
        self.workspace_id: int | None = None
        self.project_id: int | None = None
        self.zoom = "month"
        self.cursor = today_local()
        self.layout_data: dict = {}
        self.day_px = px_per_day("day")
        self._syncing = False
        self._theme = current_theme()
        self._last_view_size = (0, 0)
        self._rebuilding = False

        heading = QLabel("甘特图")
        heading.setObjectName("PageTitle")
        self.project_combo = ProjectSwitcher()
        self.project_combo.projectChosen.connect(self._project_changed)
        self.zoom_buttons: dict[str, QPushButton] = {}
        segmented = QFrame()
        segmented.setObjectName("Segmented")
        zoom_row = QHBoxLayout(segmented)
        zoom_row.setContentsMargins(3, 3, 3, 3)
        zoom_row.setSpacing(2)
        for key, label in ZOOM_LABELS:
            button = QPushButton(label)
            button.setCheckable(True)
            button.setObjectName("SegmentButton")
            button.clicked.connect(lambda _checked=False, mode=key: self.set_zoom(mode))
            self.zoom_buttons[key] = button
            zoom_row.addWidget(button)
        prev_btn = QPushButton("‹")
        prev_btn.setObjectName("SecondaryButton")
        prev_btn.setFixedSize(28, 28)
        prev_btn.clicked.connect(self._prev)
        next_btn = QPushButton("›")
        next_btn.setObjectName("SecondaryButton")
        next_btn.setFixedSize(28, 28)
        next_btn.clicked.connect(self._next)
        today_btn = QPushButton("今天")
        today_btn.setObjectName("TextButton")
        today_btn.clicked.connect(self._today)
        export_btn = QPushButton("导出")
        export_btn.setObjectName("TextButton")
        export_btn.clicked.connect(self._export)
        create_btn = QPushButton("新建任务")
        create_btn.clicked.connect(self._create_task)
        create_btn.setVisible(not read_only)
        self.project_combo.setEnabled(not read_only)
        self.range_label = QLabel()
        self.range_label.setObjectName("SectionTitle")

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.project_combo, 0)
        toolbar.addSpacing(8)
        toolbar.addWidget(create_btn)
        toolbar.addStretch()
        toolbar.addWidget(export_btn)
        toolbar.addWidget(today_btn)
        toolbar.addWidget(segmented)

        nav = QHBoxLayout()
        nav.addWidget(prev_btn)
        nav.addWidget(self.range_label)
        nav.addWidget(next_btn)
        nav.addStretch()

        self.model = QStandardItemModel(0, 2)
        self.model.setHorizontalHeaderLabels(["任务", "状态"])
        self.tree = QTreeView()
        self.tree.setModel(self.model)
        self.tree.setUniformRowHeights(True)
        self.tree.setRootIsDecorated(True)
        self.tree.clicked.connect(self._tree_clicked)
        self.tree.setHeaderHidden(False)
        self.tree.setObjectName("GanttTree")
        self.tree.header().setFixedHeight(HEADER_HEIGHT)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(1, 88)
        self.tree.setItemDelegate(BadgeDelegate(status_column=1, parent=self.tree))

        self.scene = QGraphicsScene(self)
        self.view = _GanttView(self.scene, self)
        self.view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.view.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.view.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        splitter = QSplitter()
        splitter.addWidget(self.tree)
        splitter.addWidget(self.view)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([340, 760])

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addLayout(toolbar)
        layout.addLayout(nav)
        layout.addWidget(splitter, 1)
        polish_page(self)
        self.apply_theme(current_theme())

        self.tree.verticalScrollBar().valueChanged.connect(self._sync_from_tree)
        self.view.verticalScrollBar().valueChanged.connect(self._sync_from_view)
        self.set_zoom("month")

    def apply_theme(self, theme: str) -> None:
        self._theme = theme
        self._rebuild()

    def reload(self, workspace_id: int | None, project_id: int | None = None) -> None:
        self.workspace_id = workspace_id
        preferred = project_id if project_id is not None else self.project_id
        if workspace_id is None:
            projects = []
        elif self.read_only and project_id is not None:
            project = self.services.projects.get(workspace_id, int(project_id))
            projects = [project] if project is not None else []
        else:
            projects = self.services.projects.list_active(workspace_id)
        self.project_combo.set_projects(projects, preferred)
        self.project_id = self.project_combo.currentData()
        self._rebuild()

    def select_project(self, project_id: int) -> None:
        self.reload(self.workspace_id, project_id)

    def set_zoom(self, zoom: str) -> None:
        self.zoom = zoom if zoom in {"day", "week", "month"} else "day"
        for key, button in self.zoom_buttons.items():
            button.setChecked(key == self.zoom)
        self.day_px = px_per_day(self.zoom)
        self._rebuild()

    def open_task(self, task_id: int) -> None:
        if self.workspace_id is None or self.read_only:
            return
        task = self.services.tasks.get(self.workspace_id, task_id)
        if task is None:
            return
        dialog = TaskDialog(
            services=self.services,
            workspace_id=self.workspace_id,
            project_id=int(task["project_id"]),
            task=task,
            parent=self,
        )
        dialog.exec()
        self._rebuild()
        self.dataChanged.emit()

    def _create_task(self) -> None:
        if self.workspace_id is None or self.project_id is None:
            QMessageBox.information(self, "甘特图", "请先选择项目")
            return
        dialog = TaskDialog(
            services=self.services,
            workspace_id=self.workspace_id,
            project_id=int(self.project_id),
            parent=self,
        )
        dialog.exec()
        self._rebuild()
        self.dataChanged.emit()

    def persist_bar(self, geom: dict) -> None:
        if self.workspace_id is None:
            return
        try:
            self.services.gantt.reschedule(
                self.workspace_id,
                int(geom["task_id"]),
                geom["start"],
                geom["end"],
            )
        except DomainError as exc:
            QMessageBox.warning(self, "无法调整日期", str(exc))
        self._rebuild()
        self.dataChanged.emit()

    def _project_changed(self, _project_id=None) -> None:
        self.project_id = self.project_combo.currentData()
        self._rebuild()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._rebuild()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        size = (self.view.viewport().width(), self.view.viewport().height())
        if size[0] > 0 and size != self._last_view_size:
            self._last_view_size = size
            self._rebuild()

    def _prev(self) -> None:
        from pmdesktop.services.gantt import shift_cursor

        self.cursor = shift_cursor(self.zoom, self.cursor, -1)
        self._rebuild()

    def _next(self) -> None:
        from pmdesktop.services.gantt import shift_cursor

        self.cursor = shift_cursor(self.zoom, self.cursor, 1)
        self._rebuild()

    def _today(self) -> None:
        self.cursor = today_local()
        self._rebuild()

    def _export(self) -> None:
        export_project_excel(self, self.services, self.workspace_id, self.project_id)

    def _tree_clicked(self, index) -> None:
        item = self.model.itemFromIndex(index.siblingAtColumn(0))
        if item is None:
            return
        task_id = item.data(Qt.ItemDataRole.UserRole)
        if task_id is not None:
            self.open_task(int(task_id))

    def _rebuild(self) -> None:
        if self._rebuilding:
            return
        self._rebuilding = True
        try:
            self._rebuild_body()
        finally:
            self._rebuilding = False

    def _rebuild_body(self) -> None:
        self.model.removeRows(0, self.model.rowCount())
        self.scene.clear()
        if self.workspace_id is None or self.project_id is None:
            self.range_label.setText("请选择项目")
            return
        try:
            layout = self.services.gantt.layout(
                self.workspace_id,
                int(self.project_id),
                zoom=self.zoom,
                cursor=self.cursor,
                today=today_local(),
                day_px=px_per_day(self.zoom),
            )
            if self.zoom != "month":
                start = parse_iso(layout["range_start"])
                end = parse_iso(layout["range_end"])
                if start is not None and end is not None:
                    days = (end - start).days + 1
                    px = fitted_day_px(self.zoom, days, self.view.viewport().width())
                    if px != layout["px_per_day"]:
                        layout = self.services.gantt.layout(
                            self.workspace_id,
                            int(self.project_id),
                            zoom=self.zoom,
                            cursor=self.cursor,
                            today=today_local(),
                            day_px=px,
                        )
        except DomainError as exc:
            self.range_label.setText(str(exc))
            return
        self.layout_data = layout
        self.day_px = int(layout.get("px_per_day") or px_per_day(self.zoom))
        if self.zoom == "month":
            self.range_label.setText(f"{self.cursor.year}年{self.cursor.month}月")
        else:
            self.range_label.setText(f"{layout['range_start']} → {layout['range_end']}")
        self._fill_tree(layout["tasks"])
        if self.zoom == "month":
            self._draw_month(layout)
        else:
            self._draw_timeline(layout)

    def _fill_tree(self, tasks: list[dict]) -> None:
        nodes: dict[int, QStandardItem] = {}
        for task in tasks:
            name = QStandardItem(task["name"])
            name.setData(int(task["id"]), Qt.ItemDataRole.UserRole)
            name.setEditable(False)
            status_key = task.get("status") or "todo"
            status = QStandardItem(TASK_STATUS_LABELS.get(status_key, status_key))
            status.setEditable(False)
            status.setData(status_key, ROLE_STATUS)
            parent_id = task.get("parent_id")
            if parent_id and int(parent_id) in nodes:
                nodes[int(parent_id)].appendRow([name, status])
            else:
                self.model.appendRow([name, status])
            nodes[int(task["id"])] = name
        self.tree.expandAll()
        self.tree.resizeColumnToContents(0)
        self.tree.setColumnWidth(1, 96)
        self.tree.setMinimumWidth(300)

    def _draw_timeline(self, layout: dict) -> None:
        viewport = self.view.viewport().size()
        width = max(layout["scene_width"], viewport.width(), 400)
        height = max(layout["scene_height"], viewport.height(), 200)
        self.scene.setSceneRect(0, 0, width, height)
        range_start = parse_iso(layout["range_start"])
        range_end = parse_iso(layout["range_end"])
        if range_start is None or range_end is None:
            return
        day_px = layout["px_per_day"]
        days = (range_end - range_start).days + 1
        grid_width = days * day_px
        colors = palette(self._theme)
        header_brush = QBrush(qcolor("rgba(255,255,255,0.45)" if self._theme != "dark" else "rgba(255,255,255,0.04)"))
        self.scene.addRect(0, 0, grid_width, HEADER_HEIGHT, QPen(Qt.PenStyle.NoPen), header_brush)
        self.scene.addLine(0, 36, grid_width, 36, QPen(qcolor(colors["border_subtle"])))
        month_start_x = 0
        current_month = None
        weekdays = "一二三四五六日"
        header_font = QFont()
        header_font.setPointSize(9)
        for offset in range(days):
            day = date.fromordinal(range_start.toordinal() + offset)
            x = offset * day_px
            if current_month is None:
                current_month = (day.year, day.month)
                month_start_x = x
            elif (day.year, day.month) != current_month:
                label = self.scene.addText(f"{current_month[0]}年{current_month[1]}月")
                label.setFont(header_font)
                label.document().setDocumentMargin(0)
                label.setDefaultTextColor(qcolor(colors["text"]))
                label.setPos(month_start_x + 4, 2)
                current_month = (day.year, day.month)
                month_start_x = x
            pen = QPen(qcolor(colors["border_subtle"] if day.weekday() != 0 else colors["border"]))
            self.scene.addLine(x, 0, x, height, pen)
            today = day == today_local()
            if self.zoom == "day":
                top_text = f"{day.day}"
                bottom_text = weekdays[day.weekday()]
            else:
                top_text = weekdays[day.weekday()]
                bottom_text = f"{day.day}"
            top_item = self.scene.addText(top_text)
            top_item.setFont(header_font)
            top_item.document().setDocumentMargin(0)
            top_item.setDefaultTextColor(qcolor("#0071e3" if today else colors["text_secondary"]))
            top_item.setPos(x + max((day_px - 14) / 2, 2), 40)
            bottom_item = self.scene.addText(bottom_text)
            bottom_item.setFont(header_font)
            bottom_item.document().setDocumentMargin(0)
            bottom_item.setDefaultTextColor(qcolor("#0071e3" if today else colors["text_tertiary"]))
            bottom_item.setPos(x + max((day_px - 14) / 2, 2), 56)
        self.scene.addLine(grid_width, 0, grid_width, height, QPen(qcolor(colors["border"])))
        if current_month is not None:
            label = self.scene.addText(f"{current_month[0]}年{current_month[1]}月")
            label.setFont(header_font)
            label.document().setDocumentMargin(0)
            label.setDefaultTextColor(qcolor(colors["text"]))
            label.setPos(month_start_x + 4, 2)
        row_lines = max(layout["row_count"] + 1, int((height - HEADER_HEIGHT) / ROW_HEIGHT) + 1)
        for index in range(row_lines):
            y = HEADER_HEIGHT + index * ROW_HEIGHT
            if y > height:
                break
            self.scene.addLine(0, y, grid_width, y, QPen(qcolor(colors["border_subtle"])))
        if layout.get("today_x") is not None:
            today_x = float(layout["today_x"])
            self.scene.addLine(today_x, HEADER_HEIGHT, today_x, height, QPen(QColor("#0071e3"), 2))
            tag = self.scene.addText("今天")
            tag_font = QFont()
            tag_font.setPointSize(8)
            tag_font.setBold(True)
            tag.setFont(tag_font)
            tag.document().setDocumentMargin(0)
            tag.setDefaultTextColor(QColor("#0071e3"))
            tag.setPos(min(today_x + 4, max(grid_width - 28, 0)), 18)
        for geom in layout["bars"]:
            self.scene.addItem(TaskBarItem(geom, self))
        for arrow in layout["arrows"]:
            points = arrow["points"]
            pen = QPen(QColor("#8e8e93"), 1.4)
            for start, end in zip(points, points[1:]):
                self.scene.addLine(start[0], start[1], end[0], end[1], pen)
            if len(points) >= 2:
                self._draw_arrow_head(points[-2], points[-1])

    def _draw_month(self, layout: dict) -> None:
        viewport = self.view.viewport().size()
        width = max(viewport.width(), 7 * 96)
        height = max(viewport.height(), 28 + 6 * 72)
        cell_w = width / 7
        cell_h = (height - 28) / 6
        self.scene.setSceneRect(0, 0, width, height)
        colors = palette(self._theme)
        weekdays = ["日", "一", "二", "三", "四", "五", "六"]
        for index, label in enumerate(weekdays):
            text = self.scene.addText(label)
            text.setDefaultTextColor(qcolor(colors["text_secondary"]))
            text.setPos(index * cell_w + 8, 2)
        font = QFont()
        font.setPointSize(9)
        metrics = QFontMetrics(font)
        for index, cell in enumerate(layout.get("month_cells") or []):
            row, column = divmod(index, 7)
            x = column * cell_w
            y = 28 + row * cell_h
            if cell.get("is_today"):
                fill = qcolor("rgba(0, 113, 227, 0.05)")
                pen = QPen(QColor("#0071e3"), 1)
            elif cell.get("in_month"):
                fill = qcolor("rgba(255,255,255,0.40)" if self._theme != "dark" else "rgba(255,255,255,0.04)")
                pen = QPen(qcolor(colors["border_subtle"]), 1)
            else:
                fill = qcolor("transparent")
                pen = QPen(Qt.PenStyle.NoPen)
            self.scene.addRect(x + 2, y + 2, cell_w - 4, cell_h - 4, pen, QBrush(fill))
            if not cell.get("in_month"):
                continue
            day_text = self.scene.addText(str(cell.get("day")))
            day_text.setDefaultTextColor(qcolor(colors["accent"] if cell.get("is_today") else colors["text_secondary"]))
            day_text.setPos(x + 8, y + 4)
            day = parse_iso(cell.get("date"))
            if day is None:
                continue
            chips = tasks_on_day(layout["tasks"], day)
            overflow = len(chips) > 3
            extra = len(chips) - 2 if overflow else 0
            shown = chips[:2] if overflow else chips[:3]
            for chip_index, task in enumerate(shown):
                chip_y = y + 26 + chip_index * 18
                chip = self.scene.addRect(
                    x + 6,
                    chip_y,
                    cell_w - 12,
                    16,
                    QPen(qcolor(colors["border_subtle"])),
                    QBrush(qcolor("rgba(255,255,255,0.85)" if self._theme != "dark" else "rgba(255,255,255,0.15)")),
                )
                chip.setData(0, int(task["id"]))
                chip.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
                color = QColor(TASK_STATUS_COLORS.get(task.get("status"), "#8e8e93"))
                self.scene.addEllipse(x + 10, chip_y + 5, 6, 6, QPen(Qt.PenStyle.NoPen), QBrush(color))
                name = metrics.elidedText(str(task.get("name") or ""), Qt.TextElideMode.ElideRight, cell_w - 36)
                label = self.scene.addText(name)
                label.setFont(font)
                label.setDefaultTextColor(qcolor(colors["text"]))
                label.setPos(x + 16, chip_y - 2)
                label.setData(0, int(task["id"]))
            if extra:
                more = self.scene.addText(f"+{extra}")
                more.setDefaultTextColor(qcolor(colors["text_secondary"]))
                more.setPos(x + 8, y + 26 + 2 * 18 - 2)

    def _draw_arrow_head(self, start: tuple[float, float], end: tuple[float, float]) -> None:
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        length = max((dx * dx + dy * dy) ** 0.5, 1)
        ux, uy = dx / length, dy / length
        size = 7
        left = QPointF(end[0] - ux * size - uy * size * 0.6, end[1] - uy * size + ux * size * 0.6)
        right = QPointF(end[0] - ux * size + uy * size * 0.6, end[1] - uy * size - ux * size * 0.6)
        self.scene.addPolygon(
            QPolygonF([QPointF(end[0], end[1]), left, right]),
            QPen(QColor("#8e8e93")),
            QBrush(QColor("#8e8e93")),
        )

    def _sync_from_tree(self, value: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.view.verticalScrollBar().setValue(value)
        self._syncing = False

    def _sync_from_view(self, value: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.tree.verticalScrollBar().setValue(value)
        self._syncing = False
