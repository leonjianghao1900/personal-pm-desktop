import pytest

from pmdesktop.attachments.manager import MAX_FILE_BYTES, AttachmentError


def test_attachment_count_limits_for_inbox_and_cost(admin_env):
    workspace_id = admin_env["workspace"]["id"]
    project = admin_env["projects"].create(workspace_id, "Demo Project")
    inbox = admin_env["inbox"].create(workspace_id, "Demo inbox")
    cost = admin_env["costs"].create(workspace_id, project["id"], "Demo cost", 12.5, "2026-05-01")
    manager = admin_env["attachments"]

    for index in range(5):
        manager.save(workspace_id, "inbox", inbox["id"], f"i{index}.txt", b"x")
        manager.save(workspace_id, "cost", cost["id"], f"c{index}.txt", b"x")
    with pytest.raises(AttachmentError, match="上限"):
        manager.save(workspace_id, "inbox", inbox["id"], "overflow.txt", b"x")
    with pytest.raises(AttachmentError, match="上限"):
        manager.save(workspace_id, "cost", cost["id"], "overflow.txt", b"x")


def test_attachment_rejects_oversize_and_foreign_workspace(admin_env):
    auth = admin_env["auth"]
    west = admin_env["workspace"]["id"]
    east = auth.create_workspace(auth.session, "East Workspace")["id"]
    project = admin_env["projects"].create(west, "Demo Project")
    task = admin_env["tasks"].create(west, project["id"], "Demo Task")
    manager = admin_env["attachments"]
    saved = manager.save(west, "task", task["id"], "note.txt", b"hello-demo")

    with pytest.raises(AttachmentError, match="20MB"):
        manager.save(west, "task", task["id"], "big.bin", b"x" * (MAX_FILE_BYTES + 1))
    with pytest.raises(AttachmentError, match="不存在"):
        manager.save(east, "task", task["id"], "stolen.txt", b"nope")
    with pytest.raises(AttachmentError, match="不存在"):
        manager.read(east, saved["id"])
    with pytest.raises(AttachmentError, match="不存在"):
        manager.delete(east, saved["id"])
    assert manager.read(west, saved["id"]) == b"hello-demo"
