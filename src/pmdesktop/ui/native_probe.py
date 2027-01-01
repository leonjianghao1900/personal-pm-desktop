"""Native-platform UI probe used by the macOS blank-window regression check."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path


def run_ui_probe(data_dir: str | None, capture_dir: str | None) -> int:
    if os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen":
        sys.stderr.write("ui-probe requires a native Qt platform, not offscreen\n")
        return 2
    if not capture_dir:
        sys.stderr.write("ui-probe requires --capture-dir\n")
        return 2

    from PySide6.QtWidgets import QApplication

    from pmdesktop.platform.chrome import apply_window_chrome, chrome_status
    from pmdesktop.ui.app import bootstrap, ensure_application
    from pmdesktop.ui.main_window import MainWindow
    from pmdesktop.ui.setup_wizard import SetupWizard
    from pmdesktop.ui.theme import apply_theme

    out = Path(capture_dir)
    out.mkdir(parents=True, exist_ok=True)
    target = Path(data_dir) if data_dir else out / "probe-data"
    target.mkdir(parents=True, exist_ok=True)

    app = ensure_application(["yinglong-ui-probe"])
    if app.platformName() == "offscreen":
        sys.stderr.write("ui-probe started on the offscreen platform\n")
        return 2
    context = bootstrap(str(target))
    report: dict = {"platform": app.platformName(), "captures": {}}
    try:
        apply_theme(app, "dark")
        wizard = SetupWizard(context.auth)
        wizard.show()
        wizard.raise_()
        _settle(app)
        apply_window_chrome(wizard, "dark")
        _settle(app)
        report["setup_chrome"] = chrome_status()
        report["setup_hierarchy"] = _hierarchy(wizard)
        setup_path = out / "native-setup.png"
        _capture_widget(wizard, setup_path)
        report["captures"]["setup"] = str(setup_path)
        wizard.close()

        context.auth.complete_initial_setup(
            "probe@example.com",
            "probe-password-ok",
            "Probe Admin",
        )
        workspace = context.auth.create_workspace(context.auth.session, "Probe Workspace")
        context.auth.update_user(
            context.auth.session,
            context.auth.session.user_id,
            {"workspace_id": workspace["id"]},
        )
        window = MainWindow(
            db=context.db,
            paths=context.paths,
            auth=context.auth,
            backup=context.backup,
            users=context.users,
            workspaces=context.workspaces,
            attachments=context.attachments,
        )
        window.show()
        window.raise_()
        _settle(app, 0.8)
        apply_window_chrome(window, window.theme)
        _settle(app, 0.6)
        report["main_chrome"] = chrome_status()
        report["main_hierarchy"] = _hierarchy(window)
        main_path = out / "native-main.png"
        _capture_widget(window, main_path)
        report["captures"]["main"] = str(main_path)
        window.close()
        (out / "native-probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write(f"ui-probe failed: {exc}\n")
        (out / "native-probe.json").write_text(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 1
    finally:
        context.close()
        if isinstance(app, QApplication):
            app.processEvents()


def _settle(app, seconds: float = 0.4) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.05)
    app.processEvents()


def _ns_window(widget):
    import objc
    from ctypes import c_void_p

    handle = int(widget.winId())
    view = objc.objc_object(c_void_p=c_void_p(handle))
    return view, view.window()


def _hierarchy(widget) -> dict:
    if sys.platform != "darwin":
        return {"platform": sys.platform}
    qt_view, ns_window = _ns_window(widget)
    effect = getattr(widget, "_ns_effect_view", None)
    effect_superview = None if effect is None else effect.superview()
    return {
        "qt_is_content_view": ns_window is not None and ns_window.contentView() == qt_view,
        "effect_present": effect is not None,
        "effect_is_child_of_qt_view": effect is not None and effect.superview() == qt_view,
        "effect_shares_qt_superview": effect is not None and effect_superview == qt_view.superview(),
    }


def _capture_widget(widget, dest: Path) -> None:
    if sys.platform == "darwin" and _capture_macos_window(widget, dest):
        return
    window_id = _window_number(widget)
    if window_id:
        result = subprocess.run(
            ["screencapture", "-x", "-l", str(window_id), str(dest)],
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode == 0 and dest.is_file() and dest.stat().st_size > 0:
            return
    pixmap = widget.grab()
    if pixmap.isNull() or not pixmap.save(str(dest), "PNG"):
        raise RuntimeError(f"could not capture {dest.name}")


def _window_number(widget) -> int | None:
    if sys.platform != "darwin":
        return None
    try:
        _view, ns_window = _ns_window(widget)
        if ns_window is None:
            return None
        return int(ns_window.windowNumber())
    except Exception:  # noqa: BLE001
        return None


def _capture_macos_window(widget, dest: Path) -> bool:
    try:
        import Quartz
        from AppKit import NSBitmapImageRep
    except Exception:
        return False
    window_id = _window_number(widget)
    if not window_id:
        return False
    image = Quartz.CGWindowListCreateImage(
        Quartz.CGRectNull,
        Quartz.kCGWindowListOptionIncludingWindow,
        window_id,
        Quartz.kCGWindowImageBoundsIgnoreFraming,
    )
    if image is None:
        result = subprocess.run(
            ["screencapture", "-x", "-l", str(window_id), str(dest)],
            check=False,
            capture_output=True,
            text=True,
        )
        return result.returncode == 0 and dest.is_file() and dest.stat().st_size > 0
    rep = NSBitmapImageRep.alloc().initWithCGImage_(image)
    data = rep.representationUsingType_properties_(4, None)  # NSPNGFileType
    if data is None:
        return False
    return bool(data.writeToFile_atomically_(str(dest), True))
