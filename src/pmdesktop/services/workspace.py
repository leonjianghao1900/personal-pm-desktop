"""Facade that wires workspace-scoped business services together."""

from __future__ import annotations

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.repository.connection import Database
from pmdesktop.services.dashboard import DashboardService
from pmdesktop.services.dependencies import DependencyService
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
