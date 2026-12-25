"""Field normalization shared by project, task, and inbox services."""

from __future__ import annotations

from datetime import date, datetime

from pmdesktop.services.errors import DomainError


def require_text(value, label: str, limit: int) -> str:
    if value is None:
        raise DomainError(f"{label}不能为空")
    text = str(value).strip()
    if not text:
        raise DomainError(f"{label}不能为空")
    if len(text) > limit:
        raise DomainError(f"{label}过长")
    return text


def optional_text(value, label: str, limit: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if len(text) > limit:
        raise DomainError(f"{label}过长")
    return text


def optional_date(value, label: str) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value.isoformat()
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError as exc:
        raise DomainError(f"{label}无效") from exc


def optional_datetime(value, label: str) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%S")
    text = str(value).strip()
    if not text:
        return None
    raw = text.replace("Z", "+00:00")
    try:
        datetime.fromisoformat(raw)
    except ValueError as exc:
        raise DomainError(f"{label}无效") from exc
    cleaned = text[:-1] if text.endswith("Z") else text
    if "+" in cleaned[10:]:
        cleaned = cleaned.split("+", 1)[0]
    if "T" not in cleaned and " " in cleaned:
        cleaned = cleaned.replace(" ", "T", 1)
    if len(cleaned) == 10:
        cleaned = f"{cleaned}T00:00:00"
    if len(cleaned) == 16:
        cleaned = f"{cleaned}:00"
    return cleaned[:19]


def require_choice(value, allowed: tuple[str, ...], label: str, default: str) -> str:
    if value is None or value == "":
        return default
    text = str(value)
    if text not in allowed:
        raise DomainError(f"{label}无效")
    return text


def require_progress(value) -> int:
    if value is None or value == "":
        return 0
    try:
        progress = int(value)
    except (TypeError, ValueError) as exc:
        raise DomainError("进度无效") from exc
    if not 0 <= progress <= 100:
        raise DomainError("进度必须在 0 到 100 之间")
    return progress


def require_int(value, label: str, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise DomainError(f"{label}无效") from exc


def as_flag(value) -> int:
    return 1 if value in (True, 1, "1", "true", "True") else 0
