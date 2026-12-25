"""Facade that wires workspace-scoped business services together."""

from __future__ import annotations

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.repository.connection import Database
from pmdesktop.services.categories import CostCategoryService
from pmdesktop.services.costs import CostService
from pmdesktop.services.dashboard import DashboardService
from pmdesktop.services.dependencies import DependencyService
from pmdesktop.services.excel_export import ExcelExportService
from pmdesktop.services.gantt import GanttService
from pmdesktop.services.inbox import InboxService
from pmdesktop.services.projects import ProjectService
from pmdesktop.services.tasks import TaskService


class WorkspaceServices:
    def __init__(self, db: Database, attachments: AttachmentManager):
        self.db = db
        self.attachments = attachments
        self.projects = ProjectService(db, attachments)
        self.tasks = TaskService(db, attachments)
        self.dependencies = DependencyService(db)
        self.inbox = InboxService(db, attachments, self.tasks)
        self.dashboard = DashboardService(db)
        self.costs = CostService(db, attachments)
        self.categories = CostCategoryService(db)
        self.gantt = GanttService(db, self.tasks)
        self.excel = ExcelExportService(db)
