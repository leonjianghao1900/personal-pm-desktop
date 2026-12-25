from pmdesktop.repository.migrate import SCHEMA_VERSION, current_schema_version


EXPECTED_TABLES = {
    "schema_migrations",
    "workspaces",
    "users",
    "projects",
    "tasks",
    "task_dependencies",
    "cost_categories",
    "costs",
    "inbox_items",
    "attachments",
}


def test_migrations_create_ten_tables(app_env):
    db = app_env["db"]
    rows = db.fetch_all("SELECT name FROM sqlite_master WHERE type = 'table'")
    names = {row["name"] for row in rows}
    assert EXPECTED_TABLES <= names
    assert current_schema_version(db) == SCHEMA_VERSION
    fk = db.fetch_one("PRAGMA foreign_keys")
    assert int(fk["foreign_keys"]) == 1
    journal = db.fetch_one("PRAGMA journal_mode")
    assert str(journal["journal_mode"]).lower() == "wal"


def test_migrations_are_idempotent(app_env):
    from pmdesktop.repository.migrate import apply_migrations

    apply_migrations(app_env["db"])
    rows = app_env["db"].fetch_all("SELECT version FROM schema_migrations")
    assert [row["version"] for row in rows] == [1]


def test_business_tables_require_workspace_id(app_env):
    db = app_env["db"]
    for table in (
        "projects",
        "tasks",
        "task_dependencies",
        "cost_categories",
        "costs",
        "inbox_items",
        "attachments",
    ):
        columns = {row["name"]: row for row in db.fetch_all(f"PRAGMA table_info({table})")}
        assert columns["workspace_id"]["notnull"] == 1
