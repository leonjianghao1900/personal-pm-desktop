"""Resolve bundled files for source installs and PyInstaller freezes."""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_roots() -> list[Path]:
    """Candidate directories that may contain migrations and other bundled data."""
    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    if is_frozen():
        exe_dir = Path(sys.executable).resolve().parent
        roots.extend(
            [
                exe_dir,
                exe_dir / "_internal",
                exe_dir.parent / "Resources",
                exe_dir.parent / "Frameworks",
            ]
        )
    here = Path(__file__).resolve()
    # src/pmdesktop/platform/resources.py → repo root is parents[3]
    roots.extend(
        [
            here.parents[2],  # src/ or site-packages
            here.parents[3],  # repository root in a source checkout
            Path.cwd(),
        ]
    )
    unique: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        resolved = root.resolve() if root.exists() else root
        if resolved in seen:
            continue
        seen.add(resolved)
        unique.append(root)
    return unique


def find_file(*relative_parts: str) -> Path:
    relative = Path(*relative_parts)
    for root in bundle_roots():
        candidate = root / relative
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"bundled resource not found: {relative.as_posix()}")


def find_dir(*relative_parts: str, marker: str | None = None) -> Path:
    relative = Path(*relative_parts)
    for root in bundle_roots():
        candidate = root / relative
        if not candidate.is_dir():
            continue
        if marker is None or (candidate / marker).is_file():
            return candidate
    raise FileNotFoundError(f"bundled directory not found: {relative.as_posix()}")


def migrations_dir() -> Path:
    try:
        return find_dir("migrations", marker="0001_init.sql")
    except FileNotFoundError:
        return find_dir("pmdesktop", "migrations", marker="0001_init.sql")


def icon_file(name: str) -> Path:
    relative_candidates = (
        Path("pmdesktop") / "assets" / "icons" / name,
        Path("assets") / "icons" / name,
        Path(__file__).resolve().parent.parent / "assets" / "icons" / name,
    )
    for candidate in relative_candidates:
        if candidate.is_file():
            return candidate
    for root in bundle_roots():
        for relative in (
            Path("pmdesktop") / "assets" / "icons" / name,
            Path("assets") / "icons" / name,
        ):
            candidate = root / relative
            if candidate.is_file():
                return candidate
    raise FileNotFoundError(f"icon file not found: {name}")


def theme_file(name: str) -> Path:
    relative_candidates = (
        Path("pmdesktop") / "ui" / "themes" / name,
        Path("ui") / "themes" / name,
        Path(__file__).resolve().parent.parent / "ui" / "themes" / name,
    )
    for candidate in relative_candidates:
        if candidate.is_file():
            return candidate
    for root in bundle_roots():
        for relative in (
            Path("pmdesktop") / "ui" / "themes" / name,
            Path("ui") / "themes" / name,
        ):
            candidate = root / relative
            if candidate.is_file():
                return candidate
    raise FileNotFoundError(f"theme file not found: {name}")
