import pytest

from pmdesktop.attachments.manager import AttachmentError, MAX_FILE_BYTES


def test_attachment_limits_and_path_traversal(admin_env):
    workspace_id = admin_env["workspace"]["id"]
    project = admin_env["projects"].create(workspace_id, "Demo Project")
    task = admin_env["tasks"].create(workspace_id, project["id"], "Demo Task")
    manager = admin_env["attachments"]

    saved = manager.save(workspace_id, "task", task["id"], "note.txt", b"hello-demo")
    assert saved["stored_path"].startswith("attachments/task/")
    assert manager.read(workspace_id, saved["id"]) == b"hello-demo"

    with pytest.raises(AttachmentError, match="20MB"):
        manager.save(workspace_id, "task", task["id"], "big.bin", b"x" * (MAX_FILE_BYTES + 1))

    for index in range(9):
        manager.save(workspace_id, "task", task["id"], f"n{index}.txt", b"x")
    with pytest.raises(AttachmentError, match="上限"):
        manager.save(workspace_id, "task", task["id"], "overflow.txt", b"x")

    with pytest.raises(AttachmentError, match="路径无效"):
        manager.blob_path(workspace_id, "../secret.txt")
    with pytest.raises(AttachmentError, match="路径无效"):
        manager.blob_path(workspace_id, "/tmp/abs.txt")
