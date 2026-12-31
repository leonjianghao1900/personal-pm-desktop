"""Opt-in GitHub release check. Never called unless the user clicks the button."""

from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pmdesktop import __version__

LATEST_RELEASE_URL = "https://api.github.com/repos/leonjianghao1900/personal-pm-desktop/releases/latest"
USER_AGENT = f"personal-pm-desktop/{__version__}"
NEW_ASSET_PREFIXES = ("Yinglong-", "Yinglong.")
LEGACY_ASSET_PREFIXES = ("PersonalPMDesktop-", "PersonalPMDesktop.")


class UpdateCheckError(ValueError):
    pass


def _tag_to_version(tag: str) -> str:
    return (tag or "").lstrip("vV")


def parse_version(value: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in (value or "").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts or (0,))


def is_newer(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def is_recognized_asset(name: str) -> bool:
    value = name or ""
    return value.startswith(NEW_ASSET_PREFIXES) or value.startswith(LEGACY_ASSET_PREFIXES)


def matching_release_assets(assets: list[dict] | None) -> list[str]:
    names: list[str] = []
    for asset in assets or []:
        name = str(asset.get("name") or "")
        if is_recognized_asset(name):
            names.append(name)
    return names


def check_latest_release(*, timeout: float = 5.0, opener=None) -> dict:
    request = Request(
        LATEST_RELEASE_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
    )
    fetch = opener or urlopen
    try:
        with fetch(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 404:
            raise UpdateCheckError("尚未发布可用版本") from exc
        raise UpdateCheckError("检查更新失败，请稍后重试") from exc
    except (URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
        raise UpdateCheckError("无法连接更新服务器，请检查网络后重试") from exc
    tag = str(payload.get("tag_name") or "")
    latest = _tag_to_version(tag) if tag else None
    assets = matching_release_assets(payload.get("assets") if isinstance(payload.get("assets"), list) else [])
    return {
        "current_version": __version__,
        "latest_version": latest,
        "latest_tag": tag or None,
        "has_update": bool(latest and is_newer(latest, __version__)),
        "release_url": payload.get("html_url") or "https://github.com/leonjianghao1900/personal-pm-desktop/releases",
        "release_notes": payload.get("body"),
        "asset_names": assets,
    }
