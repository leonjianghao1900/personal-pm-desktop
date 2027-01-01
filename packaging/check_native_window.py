#!/usr/bin/env python3
"""Launch the packaged macOS app on cocoa and reject a blank native window."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageStat


def _variance(path: Path) -> tuple[float, int]:
    image = Image.open(path).convert("RGB")
    stat = ImageStat.Stat(image)
    variance = sum(stat.var) / 3
    colors = image.getcolors(maxcolors=500_000)
    distinct = 0 if colors is None else len(colors)
    return variance, distinct


def _assert_not_blank(path: Path) -> None:
    if not path.is_file():
        raise SystemExit(f"missing capture: {path}")
    variance, distinct = _variance(path)
    print(f"{path.name}: variance={variance:.2f} distinct_colors={distinct}")
    if variance < 40 or distinct < 12:
        raise SystemExit(f"{path.name} looks blank or nearly solid")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True, help="Path to Yinglong.app or the Yinglong binary")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    app = Path(args.app)
    binary = app / "Contents" / "MacOS" / "Yinglong" if app.suffix == ".app" or app.name.endswith(".app") else app
    if not binary.is_file():
        raise SystemExit(f"missing packaged binary: {binary}")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    data_dir = out / "probe-data"
    env = os.environ.copy()
    env.pop("QT_QPA_PLATFORM", None)
    env.pop("YINGLONG_NO_VIBRANCY", None)
    env["QT_MAC_WANTS_LAYER"] = "1"

    command = [
        str(binary),
        "--ui-probe",
        "--data-dir",
        str(data_dir),
        "--capture-dir",
        str(out),
    ]
    print("running", " ".join(command))
    completed = subprocess.run(command, env=env, check=False, capture_output=True, text=True)
    sys.stdout.write(completed.stdout)
    sys.stderr.write(completed.stderr)
    if completed.returncode != 0:
        raise SystemExit(f"ui-probe exited {completed.returncode}")

    report_path = out / "native-probe.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report.get("platform") == "offscreen":
        raise SystemExit("probe ran offscreen")

    for name in ("native-setup.png", "native-main.png"):
        _assert_not_blank(out / name)

    hierarchy = report.get("main_hierarchy") or {}
    if hierarchy.get("effect_is_child_of_qt_view"):
        raise SystemExit("vibrancy view is a child of the Qt view and can cover the UI")
    chrome = report.get("main_chrome") or {}
    if chrome.get("effect") not in {"vibrancy", "solid"}:
        raise SystemExit(f"unexpected chrome effect: {chrome}")
    if chrome.get("effect") == "solid":
        print("native vibrancy fell back to solid; window content is still visible")
    print("native cocoa window check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
