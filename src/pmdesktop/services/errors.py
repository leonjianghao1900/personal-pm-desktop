"""Domain errors for workspace-scoped business operations."""

from __future__ import annotations


class DomainError(ValueError):
    """Raised when a business rule is violated or a record is missing."""
