#!/usr/bin/env python3
"""Build Personal PM Desktop with PyInstaller on Windows, macOS, or Linux."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "packaging" / "personal-pm-desktop.spec"


def read_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'(?m)^version\s*=\s*"([^"]+)"', text)
    if not match:
        raise SystemExit("could not read project version from pyproject.toml")
    return match.group(1)


def clean() -> None:
    for name in ("build", "dist"):
        path = ROOT / name
        if path.exists():
            shutil.rmtree(path)


def run_pyinstaller() -> None:
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build"),
        str(SPEC),
    ]
    subprocess.run(command, cwd=ROOT, check=True)


def expected_output() -> Path:
    if sys.platform == "darwin":
        return ROOT / "dist" / "PersonalPMDesktop.app"
    if sys.platform == "win32":
        return ROOT / "dist" / "PersonalPMDesktop" / "PersonalPMDesktop.exe"
    return ROOT / "dist" / "PersonalPMDesktop" / "PersonalPMDesktop"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Personal PM Desktop with PyInstaller")
    parser.add_argument("--skip-clean", action="store_true", help="Keep existing build/ and dist/")
    args = parser.parse_args(argv)

    version = read_version()
    os.environ.setdefault("PM_VERSION", version)
    if not args.skip_clean:
        clean()
    run_pyinstaller()
    output = expected_output()
    if not output.exists():
        raise SystemExit(f"build finished but {output} is missing")
    print(f"built {output} (version {version})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
