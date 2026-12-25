"""Shared time helpers. Timestamps are stored as UTC text."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

# Dashboard month boundaries follow Asia/Shanghai (UTC+8, no DST).
APP_ZONE = timezone(timedelta(hours=8), "Asia/Shanghai")


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%S")


def utcnow_z() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_local(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(APP_ZONE)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(APP_ZONE)


def today_local(now: datetime | None = None) -> date:
    return now_local(now).date()


def month_key(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"
