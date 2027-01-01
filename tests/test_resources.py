from pmdesktop.platform.resources import icon_file, migrations_dir, theme_file
from pmdesktop.repository.migrate import migrations_dir as migrate_migrations_dir


def test_migrations_and_themes_resolve_from_source_tree():
    directory = migrations_dir()
    assert (directory / "0001_init.sql").is_file()
    assert migrate_migrations_dir() == directory
    assert theme_file("light.qss").is_file()
    assert theme_file("dark.qss").is_file()
    assert "QWidget" in theme_file("light.qss").read_text(encoding="utf-8")
    assert icon_file("yinglong.png").is_file()
    from pmdesktop.ui.icons import lucide_svg

    assert lucide_svg("layout-dashboard").is_file()
    assert lucide_svg("inbox").is_file()
