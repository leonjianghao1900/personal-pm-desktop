import json
import zipfile
from pathlib import Path

import pytest

from pmdesktop.backup.codec import export_payload, read_zip
from pmdesktop.backup.errors import BackupError
from pmdesktop.backup.validator import normalize
from tests.conftest import FIXTURES, USER_PASSWORD


def _write_zip(tmp_path: Path, payload: dict, files: dict[str, bytes] | None = None) -> Path:
    path = tmp_path / "backup.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("backup.json", json.dumps(payload, ensure_ascii=False))
        for name, content in (files or {}).items():
            archive.writestr(name, content)
    return path


def test_v1_cost_name_fallback():
    payload = json.loads((FIXTURES / "v1.json").read_text(encoding="utf-8"))
    tables = normalize(payload)
    assert tables["costs"][0]["name"] == "Demo cement"


def test_reject_future_version():
    payload = json.loads((FIXTURES / "v3.json").read_text(encoding="utf-8"))
    payload["version"] = 4
    with pytest.raises(BackupError, match="升级"):
        normalize(payload)


def test_reject_duplicate_ids_and_cycles_and_bad_fk():
    payload = json.loads((FIXTURES / "v2.json").read_text(encoding="utf-8"))
    payload["projects"].append(dict(payload["projects"][0]))
    with pytest.raises(BackupError, match="id 重复"):
        normalize(payload)

    payload = json.loads((FIXTURES / "v2.json").read_text(encoding="utf-8"))
    payload["tasks"][0]["parent_id"] = 2
    with pytest.raises(BackupError, match="循环"):
        normalize(payload)

    payload = json.loads((FIXTURES / "v2.json").read_text(encoding="utf-8"))
    payload["task_dependencies"].append({
        "id": 2,
        "predecessor_id": 2,
        "successor_id": 1,
        "dep_type": "FS",
        "created_at": "2026-01-01T00:00:00",
    })
    with pytest.raises(BackupError, match="循环"):
        normalize(payload)

    payload = json.loads((FIXTURES / "v3.json").read_text(encoding="utf-8"))
    payload["tasks"][0]["project_id"] = 99
    with pytest.raises(BackupError, match="项目不存在"):
        normalize(payload)


def test_reject_path_traversal_and_bad_amount_progress():
    payload = json.loads((FIXTURES / "v3.json").read_text(encoding="utf-8"))
    payload["attachments"][0]["stored_path"] = "../etc/passwd"
    with pytest.raises(BackupError, match="路径无效"):
        normalize(payload)

    payload = json.loads((FIXTURES / "v3.json").read_text(encoding="utf-8"))
    payload["attachments"][0]["stored_path"] = "/abs/attachments/task/1/aa.txt"
    with pytest.raises(BackupError, match="路径无效"):
        normalize(payload)

    payload = json.loads((FIXTURES / "v3.json").read_text(encoding="utf-8"))
    payload["costs"][0]["amount"] = 0
    with pytest.raises(BackupError, match="金额"):
        normalize(payload)

    payload = json.loads((FIXTURES / "v3.json").read_text(encoding="utf-8"))
    payload["tasks"][0]["progress"] = 140
    with pytest.raises(BackupError, match="进度"):
        normalize(payload)


def test_normalize_invalid_status_priority_and_truncate_datetime():
    payload = json.loads((FIXTURES / "v3.json").read_text(encoding="utf-8"))
    payload["tasks"][0]["status"] = "nope"
    payload["tasks"][0]["priority"] = "nope"
    payload["tasks"][0]["created_at"] = "2026-01-01T00:00:00.123456Z"
    tables = normalize(payload)
    assert tables["tasks"][0]["status"] == "todo"
    assert tables["tasks"][0]["priority"] == "normal"
    assert tables["tasks"][0]["created_at"] == "2026-01-01T00:00:00"


@pytest.mark.parametrize("name", ["v1.json", "v2.json", "v3.json"])
def test_json_import_export_roundtrip(admin_env, tmp_path, name):
    source = FIXTURES / name
    result = admin_env["backup"].import_into_workspace(admin_env["workspace"]["id"], source)
    assert result.rollback_path is not None
    assert result.rollback_path.is_file()
    exported = export_payload(admin_env["db"], admin_env["workspace"]["id"])
    assert exported["version"] == 3
    assert exported["schema_version"] == 1
    assert exported["generator"].startswith("personal-pm-desktop/")
    assert "workspace_id" not in exported["projects"][0]
    assert "users" not in exported
    names = {row["name"] for row in exported["projects"]}
    assert "Demo Project" in names
    out = tmp_path / "roundtrip.json"
    admin_env["backup"].export_json(admin_env["workspace"]["id"], out)
    again = json.loads(out.read_text(encoding="utf-8"))
    assert again["projects"][0]["name"] == "Demo Project"


def test_v3_zip_roundtrip_with_attachment(admin_env, tmp_path):
    payload = json.loads((FIXTURES / "v3.json").read_text(encoding="utf-8"))
    blob = (FIXTURES / "demo-note.txt").read_bytes()
    source = FIXTURES / "v3-with-attachment.zip"
    if not source.is_file():
        source = _write_zip(
            tmp_path,
            payload,
            {"attachments/task/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.txt": blob},
        )
    result = admin_env["backup"].import_into_workspace(admin_env["workspace"]["id"], source)
    assert result.counts["attachments"] == 1
    attachments = admin_env["db"].fetch_all(
        "SELECT * FROM attachments WHERE workspace_id = ?",
        (admin_env["workspace"]["id"],),
    )
    assert len(attachments) == 1
    stored = attachments[0]["stored_path"]
    assert stored == "attachments/task/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.txt"
    content = admin_env["attachments"].blob_path(admin_env["workspace"]["id"], stored).read_bytes()
    assert content.startswith(b"demo-attachment-ok")

    exported = tmp_path / "out.zip"
    admin_env["backup"].export_zip(admin_env["workspace"]["id"], exported)
    roundtrip_payload, files = read_zip(exported.read_bytes())
    assert roundtrip_payload["attachments"][0]["stored_path"] == stored
    assert files[stored].startswith(b"demo-attachment-ok")


def test_import_strips_ws_prefix_and_accepts_alternate_zip_paths(admin_env, tmp_path):
    payload = json.loads((FIXTURES / "v3.json").read_text(encoding="utf-8"))
    payload["attachments"][0]["stored_path"] = "ws/9/attachments/task/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.txt"
    source = _write_zip(
        tmp_path,
        payload,
        {"task/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.txt": b"demo-attachment-ok"},
    )
    admin_env["backup"].import_into_workspace(admin_env["workspace"]["id"], source)
    row = admin_env["db"].fetch_one(
        "SELECT stored_path FROM attachments WHERE workspace_id = ?",
        (admin_env["workspace"]["id"],),
    )
    assert row["stored_path"] == "attachments/task/1/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.txt"
    content = admin_env["attachments"].blob_path(
        admin_env["workspace"]["id"], row["stored_path"]
    ).read_bytes()
    assert content == b"demo-attachment-ok"


def test_id_remapping_does_not_touch_other_workspace(admin_env, tmp_path):
    auth = admin_env["auth"]
    east = auth.create_workspace(auth.session, "East Workspace")
    east_project = admin_env["projects"].create(east["id"], "Keep East")
    source = FIXTURES / "v3.json"
    admin_env["backup"].import_into_workspace(admin_env["workspace"]["id"], source)
    imported = admin_env["projects"].list_for_workspace(admin_env["workspace"]["id"])
    assert imported[0]["name"] == "Demo Project"
    assert imported[0]["id"] != 1 or east_project["id"] != imported[0]["id"]
    kept = admin_env["projects"].get(east["id"], east_project["id"])
    assert kept["name"] == "Keep East"
    west_ids = {row["id"] for row in imported}
    assert east_project["id"] not in west_ids


def test_import_into_new_workspace(admin_env):
    result = admin_env["backup"].import_into_new_workspace(
        FIXTURES / "v2.json",
        "Imported Demo",
        actor=admin_env["auth"].session,
    )
    workspace = admin_env["workspaces"].get(result.workspace_id)
    assert workspace["name"] == "Imported Demo"
    projects = admin_env["projects"].list_for_workspace(result.workspace_id)
    assert projects[0]["name"] == "Demo Project"
    original = admin_env["projects"].list_for_workspace(admin_env["workspace"]["id"])
    assert original == []


def test_full_instance_backup_restore_omits_password_hash(admin_env, tmp_path):
    auth = admin_env["auth"]
    auth.create_user_record(
        actor=auth.session,
        email="member@example.com",
        password=USER_PASSWORD,
        display_name="Demo Member",
        role="user",
        workspace_id=admin_env["workspace"]["id"],
    )
    admin_env["projects"].create(admin_env["workspace"]["id"], "Demo Project")
    dest = tmp_path / "full.zip"
    admin_env["backup"].export_full_instance(dest, actor=admin_env["auth"].session)
    with zipfile.ZipFile(dest) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        dumped = json.dumps(manifest)
        assert manifest["kind"] == "full-instance"
        assert "password_hash" not in dumped
        emails = {row["email"] for row in manifest["users"]}
        assert emails == {"admin@example.com", "member@example.com"}

    other_dir = tmp_path / "other"
    from tests.conftest import resolve_paths
    from pmdesktop.repository.connection import Database
    from pmdesktop.repository.migrate import apply_migrations
    from pmdesktop.attachments.manager import AttachmentManager
    from pmdesktop.backup.service import BackupService

    paths = resolve_paths(other_dir)
    db = Database(paths.db_path)
    apply_migrations(db)
    backup = BackupService(db, paths, AttachmentManager(db, paths.blobs_dir))
    result = backup.import_full_instance(dest, admin_password="restored-admin-password")
    assert result["workspaces"] == 1
    assert result["users"] == 2
    users = db.fetch_all("SELECT email, password_hash, must_rotate_password FROM users")
    assert {row["email"] for row in users} == {"admin@example.com", "member@example.com"}
    member = next(row for row in users if row["email"] == "member@example.com")
    admin = next(row for row in users if row["email"] == "admin@example.com")
    assert member["must_rotate_password"] == 1
    assert admin["must_rotate_password"] == 0
    assert "member@example.com" in (result.get("temporary_passwords") or {})
    projects = db.fetch_all("SELECT name FROM projects")
    assert projects[0]["name"] == "Demo Project"
    db.close()


def test_single_workspace_import_rejects_full_instance(admin_env, tmp_path):
    dest = tmp_path / "full.zip"
    admin_env["backup"].export_full_instance(dest, actor=admin_env["auth"].session)
    with pytest.raises(BackupError):
        admin_env["backup"].import_into_workspace(admin_env["workspace"]["id"], dest)
