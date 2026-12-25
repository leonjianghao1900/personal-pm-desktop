import os
from pathlib import Path

from PIL import Image
from PySide6.QtGui import QIcon

from pmdesktop.branding import APP_DISPLAY_NAME, load_app_icon
from pmdesktop.platform.resources import icon_file
from pmdesktop.ui.app import ensure_application
from pmdesktop.ui.login_dialog import LoginDialog
from pmdesktop.ui.main_window import MainWindow
from pmdesktop.ui.setup_wizard import SetupWizard

ICON_DIR = Path(__file__).resolve().parents[1] / "src" / "pmdesktop" / "assets" / "icons"
PACK_DIR = Path(__file__).resolve().parents[1] / "packaging" / "icons"
PNG_SIZES = (16, 32, 64, 128, 256, 512, 1024)


def _assert_transparent_icon(path: Path) -> None:
    image = Image.open(path).convert("RGBA")
    width, height = image.size
    assert width == height
    for corner in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
        assert image.getpixel(corner)[3] == 0
    assert image.getpixel((width // 2, height // 2))[3] >= 250


def test_bundled_icon_files_exist_with_transparent_corners():
    required = ["yinglong.png", "yinglong-bw-dark.png", "yinglong-bw-light.png"]
    required.extend(f"yinglong-{size}.png" for size in PNG_SIZES)
    for name in required:
        path = ICON_DIR / name
        assert path.is_file(), name
        _assert_transparent_icon(path)
        assert icon_file(name).is_file()


def test_windows_and_macos_icons_parse():
    ico = Image.open(PACK_DIR / "yinglong.ico")
    sizes = set(ico.info.get("sizes") or [])
    for size in (16, 24, 32, 48, 64, 128, 256):
        assert (size, size) in sizes
    icns = Image.open(PACK_DIR / "yinglong.icns")
    icns.load()
    assert icns.size[0] >= 16
    data = (PACK_DIR / "yinglong.icns").read_bytes()
    assert data[:4] == b"icns"


def test_qicon_and_brand_titles_load_offscreen(admin_env):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = ensure_application()
    icon = load_app_icon()
    assert isinstance(icon, QIcon)
    assert not icon.isNull()
    assert app.applicationDisplayName() == APP_DISPLAY_NAME
    assert not app.windowIcon().isNull()

    wizard = SetupWizard(admin_env["auth"])
    login = LoginDialog(admin_env["auth"])
    window = MainWindow(
        db=admin_env["db"],
        paths=admin_env["paths"],
        auth=admin_env["auth"],
        backup=admin_env["backup"],
        users=admin_env["users"],
        workspaces=admin_env["workspaces"],
        attachments=admin_env["attachments"],
    )
    try:
        assert wizard.windowTitle() == APP_DISPLAY_NAME
        assert login.windowTitle() == APP_DISPLAY_NAME
        assert window.windowTitle() == APP_DISPLAY_NAME
        brand = window.findChild(type(window.user_label), "BrandTitle")
        assert brand is not None
        assert brand.text() == APP_DISPLAY_NAME
        logo = window.findChild(type(window.user_label), "BrandLogo")
        assert logo is not None
        assert logo.pixmap() is not None and not logo.pixmap().isNull()
        settings = window.pages["settings"]
        about = settings.findChild(type(window.user_label), "AboutTitle")
        assert about is not None
        assert "应龙桌面" in about.text()
        assert "Yinglong" in about.text()
    finally:
        wizard.close()
        login.close()
        window.close()
