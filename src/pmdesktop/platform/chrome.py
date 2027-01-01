"""Native window chrome: macOS vibrancy and Windows 11 Mica, with solid fallbacks."""

from __future__ import annotations

import os
import sys
from typing import Any

CHROME_STATUS: dict[str, Any] = {
    "platform": sys.platform,
    "effect": "solid",
    "unified_titlebar": False,
    "error": None,
}


def chrome_status() -> dict[str, Any]:
    return dict(CHROME_STATUS)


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
    if _is_offscreen():
        CHROME_STATUS["error"] = "offscreen platform uses solid fallback"
        _mark_effect_property(window)
        return chrome_status()
    try:
        if sys.platform == "darwin":
            _apply_macos(window, theme)
        elif sys.platform == "win32":
            _apply_windows(window, theme)
    except Exception as exc:  # noqa: BLE001 — chrome must degrade to solid colors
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


def _apply_macos(window, theme: str) -> None:
    window.setUnifiedTitleAndToolBarOnMac(True)
    try:
        _macos_native(window, theme)
    except Exception as exc:  # noqa: BLE001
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
    from Foundation import NSMakeRect

    handle = int(window.winId())
    if handle == 0:
        raise RuntimeError("native window handle unavailable")
    view = objc.objc_object(c_void_p=c_void_p(handle))
    ns_window = view.window()
    if ns_window is None:
        raise RuntimeError("NSWindow unavailable")

    ns_window.setTitlebarAppearsTransparent_(True)
    ns_window.setTitleVisibility_(NSWindowTitleHidden)
    mask = int(ns_window.styleMask()) | int(NSWindowStyleMaskFullSizeContentView)
    ns_window.setStyleMask_(mask)
    appearance_name = "NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua"
    ns_window.setAppearance_(NSAppearance.appearanceNamed_(appearance_name))

    content = ns_window.contentView()
    existing = getattr(window, "_ns_effect_view", None)
    if existing is not None:
        existing.removeFromSuperview()
    bounds = content.bounds()
    effect = objc.lookUpClass("NSVisualEffectView").alloc().initWithFrame_(
        NSMakeRect(0, 0, bounds.size.width, bounds.size.height)
    )
    effect.setMaterial_(NSVisualEffectMaterialSidebar)
    effect.setBlendingMode_(NSVisualEffectBlendingModeBehindWindow)
    effect.setState_(NSVisualEffectStateActive)
    effect.setAutoresizingMask_(18)  # width + height sizable
    content.addSubview_positioned_relativeTo_(effect, 0, None)  # NSWindowBelow
    window._ns_effect_view = effect  # noqa: SLF001 — keep native view alive
    CHROME_STATUS["effect"] = "vibrancy"
    CHROME_STATUS["unified_titlebar"] = True


def _apply_windows(window, theme: str) -> None:
    import ctypes
    from ctypes import wintypes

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
