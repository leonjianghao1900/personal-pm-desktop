"""Native window chrome: macOS vibrancy and Windows 11 Mica, with solid fallbacks."""

from __future__ import annotations

import os
import sys
from typing import Any

# AppKit NSWindowOrderingMode. 0 is NSWindowOut, not "below".
NS_WINDOW_BELOW = -1

CHROME_STATUS: dict[str, Any] = {
    "platform": sys.platform,
    "effect": "solid",
    "unified_titlebar": False,
    "error": None,
}


def chrome_status() -> dict[str, Any]:
    return dict(CHROME_STATUS)


def native_chrome_disabled(window=None) -> bool:
    """Environment variable wins over the saved setting."""
    flag = os.environ.get("YINGLONG_NO_VIBRANCY", "").strip().lower()
    if flag in {"1", "true", "yes", "on"}:
        return True
    try:
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None and bool(app.property("disableNativeChrome")):
            return True
    except Exception:  # noqa: BLE001
        pass
    paths = getattr(window, "paths", None)
    if paths is not None:
        try:
            return bool(paths.load_config().get("disable_native_chrome"))
        except Exception:  # noqa: BLE001 — a bad config must not block startup
            return False
    return False


def _is_offscreen() -> bool:
    if os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen":
        return True
    try:
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication.instance()
        if app is not None and app.platformName() == "offscreen":
            return True
    except Exception:  # noqa: BLE001
        return False
    return False


def apply_window_chrome(window, theme: str) -> dict[str, Any]:
    """Apply native materials when available. Never raises to the UI."""
    CHROME_STATUS.update(
        {
            "platform": sys.platform,
            "effect": "solid",
            "unified_titlebar": False,
            "error": None,
        }
    )
    if native_chrome_disabled(window):
        CHROME_STATUS["error"] = "native chrome disabled"
        _clear_native_effect(window)
        _mark_effect_property(window)
        return chrome_status()
    if _is_offscreen():
        CHROME_STATUS["error"] = "offscreen platform uses solid fallback"
        _clear_macos_effect(window)
        _mark_effect_property(window)
        return chrome_status()
    try:
        if sys.platform == "darwin":
            _apply_macos(window, theme)
        elif sys.platform == "win32":
            _apply_windows(window, theme)
    except Exception as exc:  # noqa: BLE001 — chrome must degrade to solid colors
        _clear_native_effect(window)
        CHROME_STATUS["effect"] = "solid"
        CHROME_STATUS["unified_titlebar"] = False
        CHROME_STATUS["error"] = str(exc)
    _mark_effect_property(window)
    return chrome_status()


def _mark_effect_property(window) -> None:
    effect = CHROME_STATUS["effect"]
    window.setProperty("chromeEffect", effect)
    sidebar = getattr(window, "sidebar", None)
    if sidebar is not None:
        sidebar.setProperty("chromeEffect", effect)
        sidebar.style().unpolish(sidebar)
        sidebar.style().polish(sidebar)
    style = window.style()
    if style is not None:
        style.unpolish(window)
        style.polish(window)
    window.update()


def _clear_native_effect(window) -> None:
    if sys.platform == "darwin":
        _clear_macos_effect(window)
    elif sys.platform == "win32":
        _clear_windows_backdrop(window)


def _clear_macos_effect(window) -> None:
    existing = getattr(window, "_ns_effect_view", None)
    if existing is None:
        return
    try:
        existing.removeFromSuperview()
    except Exception:  # noqa: BLE001
        pass
    window._ns_effect_view = None  # noqa: SLF001


def _apply_macos(window, theme: str) -> None:
    window.setUnifiedTitleAndToolBarOnMac(True)
    try:
        _macos_native(window, theme)
    except Exception as exc:  # noqa: BLE001
        _clear_macos_effect(window)
        CHROME_STATUS["error"] = str(exc)
        CHROME_STATUS["effect"] = "solid"
        CHROME_STATUS["unified_titlebar"] = True


def _macos_native(window, theme: str) -> None:
    import objc
    from ctypes import c_void_p
    from AppKit import (
        NSAppearance,
        NSVisualEffectBlendingModeBehindWindow,
        NSVisualEffectMaterialSidebar,
        NSVisualEffectStateActive,
        NSWindowStyleMaskFullSizeContentView,
        NSWindowTitleHidden,
    )

    handle = int(window.winId())
    if handle == 0:
        raise RuntimeError("native window handle unavailable")
    qt_view = objc.objc_object(c_void_p=c_void_p(handle))
    ns_window = qt_view.window()
    if ns_window is None:
        raise RuntimeError("NSWindow unavailable")

    # Keep the Qt view as the window content. Replacing contentView, or adding
    # the effect view as a child of the Qt view, covers the Qt rendering layer.
    ns_window.setTitlebarAppearsTransparent_(True)
    ns_window.setTitleVisibility_(NSWindowTitleHidden)
    mask = int(ns_window.styleMask())
    if mask & int(NSWindowStyleMaskFullSizeContentView) == 0:
        ns_window.setStyleMask_(mask | int(NSWindowStyleMaskFullSizeContentView))
        if qt_view.window() is None or ns_window.contentView() is None:
            raise RuntimeError("Qt view detached after style mask change")

    appearance_name = "NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua"
    ns_window.setAppearance_(NSAppearance.appearanceNamed_(appearance_name))

    superview = qt_view.superview()
    if superview is None:
        raise RuntimeError("Qt view has no superview to place vibrancy behind")

    _clear_macos_effect(window)
    effect = objc.lookUpClass("NSVisualEffectView").alloc().initWithFrame_(qt_view.frame())
    effect.setMaterial_(NSVisualEffectMaterialSidebar)
    effect.setBlendingMode_(NSVisualEffectBlendingModeBehindWindow)
    effect.setState_(NSVisualEffectStateActive)
    effect.setAutoresizingMask_(18)  # width + height sizable
    # NSWindowBelow relative to the Qt view: vibrancy stays underneath Qt painting.
    superview.addSubview_positioned_relativeTo_(effect, NS_WINDOW_BELOW, qt_view)
    window._ns_effect_view = effect  # noqa: SLF001 — keep native view alive
    CHROME_STATUS["effect"] = "vibrancy"
    CHROME_STATUS["unified_titlebar"] = True


def _clear_windows_backdrop(window) -> None:
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = wintypes.HWND(int(window.winId()))
        none = ctypes.c_int(1)  # DWMSBT_NONE
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(none), ctypes.sizeof(none))
    except Exception:  # noqa: BLE001
        return


def _apply_windows(window, theme: str) -> None:
    import ctypes
    from ctypes import wintypes

    # Mica is a DWM backdrop behind the HWND. It does not replace or cover the
    # Qt surface. Still refuse to mark the Qt window translucent: if the backdrop
    # call fails, an unpainted transparent window would look blank.
    hwnd = wintypes.HWND(int(window.winId()))
    dwmapi = ctypes.windll.dwmapi
    dark = ctypes.c_int(1 if theme == "dark" else 0)
    DWMWA_USE_IMMERSIVE_DARK_MODE = 20
    dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark), ctypes.sizeof(dark))

    build = sys.getwindowsversion().build  # type: ignore[attr-defined]
    if build < 22000:
        CHROME_STATUS["effect"] = "solid"
        return

    DWMWA_SYSTEMBACKDROP_TYPE = 38
    DWMSBT_MAINWINDOW = 2  # Mica
    backdrop = ctypes.c_int(DWMSBT_MAINWINDOW)
    result = dwmapi.DwmSetWindowAttribute(
        hwnd,
        DWMWA_SYSTEMBACKDROP_TYPE,
        ctypes.byref(backdrop),
        ctypes.sizeof(backdrop),
    )
    if result != 0:
        DWMSBT_TRANSIENTWINDOW = 3  # Acrylic
        backdrop = ctypes.c_int(DWMSBT_TRANSIENTWINDOW)
        result = dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_SYSTEMBACKDROP_TYPE,
            ctypes.byref(backdrop),
            ctypes.sizeof(backdrop),
        )
        if result != 0:
            CHROME_STATUS["effect"] = "solid"
            return
        CHROME_STATUS["effect"] = "acrylic"
        return
    CHROME_STATUS["effect"] = "mica"
