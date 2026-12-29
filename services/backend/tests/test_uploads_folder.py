"""An uploads folder that belongs to root is noticed before a photo is lost (#448)."""

import io
from pathlib import Path

import pytest

from config import settings
from utils import uploads_folder

NEEDS = "cannot be saved. On the server, that folder has to belong to user"


@pytest.fixture
def not_ours(tmp_path, monkeypatch):
    """The folder of the host that Docker made itself."""
    from api.endpoints import order_attachments, recipe_attachments

    root = tmp_path / "uploads"
    root.mkdir()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(root))
    for module in (order_attachments, recipe_attachments):
        monkeypatch.setattr(module, "UPLOAD_DIR", root)
    monkeypatch.setattr(uploads_folder.os, "access", lambda path, mode: Path(path) != root)
    make = Path.mkdir

    def mkdir(path, *args, **kwargs):
        if path != root and path.is_relative_to(root):
            raise PermissionError(13, "Permission denied", str(path))
        return make(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", mkdir)
    return root


def test_the_start_and_the_health_check_say_it(not_ours, root_client, caplog):
    from fastapi.testclient import TestClient
    from main import app

    with TestClient(app) as started:
        health = started.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "degraded"
    assert NEEDS in health.json()["detail"]
    assert str(not_ours) not in health.text  # anybody may read this page
    said = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
    assert any(NEEDS in line and str(not_ours) in line and "chown -R" in line for line in said)


def test_a_folder_that_is_fine_is_not_mentioned(tmp_path, monkeypatch, root_client):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    assert NEEDS not in root_client.get("/health").text


def test_whoever_adds_a_file_is_told_why_it_fails(not_ours, client):
    recipe = client.post("/recipes", json={"name": "Pale"}).json()
    bill = {"file": ("bill.pdf", io.BytesIO(b"%PDF-1.4"), "application/pdf")}
    for path in (f"/recipes/{recipe['id']}/attachments", "/inventory/orders/A1/attachments"):
        answer = client.post(path, files=bill)
        assert answer.status_code == 500, path
        assert NEEDS in answer.json()["detail"], path


def test_a_folder_inside_it_that_is_not_ours_counts_as_well(not_ours, client, monkeypatch):
    """The folder is fine, the one of this recipe is root's."""
    recipe = client.post("/recipes", json={"name": "Pale"}).json()
    from api.endpoints import recipe_attachments

    monkeypatch.setattr(recipe_attachments, "get_upload_path", lambda _: not_ours)

    def refused(*_):
        raise PermissionError(13, "Permission denied", str(not_ours / "x.pdf"))

    monkeypatch.setattr(recipe_attachments, "save_upload_capped", refused)
    bill = {"file": ("bill.pdf", io.BytesIO(b"%PDF-1.4"), "application/pdf")}
    assert NEEDS in client.post(f"/recipes/{recipe['id']}/attachments", files=bill).json()["detail"]


@pytest.mark.parametrize("error", [
    PermissionError(13, "Permission denied", "/etc/shadow"),
    PermissionError(1, "Operation not permitted"),
    FileNotFoundError(2, "No such file", "x"),
    ValueError("x"),
])
def test_another_trouble_is_not_called_that(tmp_path, monkeypatch, error):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    assert uploads_folder.why(error) is None
