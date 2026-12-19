"""Tests of the HTTP service and of project storage."""
import pytest
from fastapi.testclient import TestClient

from backend import app as service
from backend.storage import ProjectStore

GOOD = "CREATE CIRCLE BALL AT (50, 100) RADIUS 20\nWAIT 1 SECOND"
BAD = "MOVE CAR TO (1, 1) IN 1 SECOND"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "store", ProjectStore(tmp_path))
    return TestClient(service.app)


def test_compile_returns_every_stage(client):
    body = client.post("/api/compile", json={"source": GOOD}).json()
    assert body["ok"]
    for stage in ("tokens", "ast", "symbols", "ir", "optimized_ir", "binary", "metrics", "source_map"):
        assert body[stage]


def test_editor_is_never_served_from_an_old_cache(client):
    response = client.get("/")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-cache"


def test_rejected_program_has_errors_and_no_binary(client):
    body = client.post("/api/compile", json={"source": BAD}).json()
    assert not body["ok"] and body["binary"] is None
    assert body["diagnostics"][0]["line"] == 1


def test_save_and_reopen(client, tmp_path):
    saved = client.put("/api/projects/demo", json={"source": GOOD, "width": 400, "height": 300}).json()
    assert (saved["source_file"], saved["binary_file"]) == ("demo.ms", "demo.msc")
    opened = client.get("/api/projects/demo").json()
    assert (opened["source"], opened["width"], opened["height"]) == (GOOD, 400, 300)
    assert client.get("/api/projects").json()[0]["name"] == "demo"


def test_compiled_file_opens_without_its_source(client, tmp_path):
    client.put("/api/projects/demo", json={"source": GOOD})
    (tmp_path / "demo.ms").unlink()
    data = client.get("/api/projects/demo/binary").content
    assert data == (tmp_path / "demo.msc").read_bytes() and data[:4] == b"MSC1"
    assert client.get("/api/projects/demo").status_code == 410


def test_saving_errors_removes_the_outdated_binary(client, tmp_path):
    client.put("/api/projects/demo", json={"source": GOOD})
    saved = client.put("/api/projects/demo", json={"source": BAD, "overwrite": True}).json()
    assert saved["binary_file"] is None and not (tmp_path / "demo.msc").exists()
    assert client.get("/api/projects/demo/binary").status_code == 404


def test_existing_project_is_not_replaced_by_accident(client):
    client.put("/api/projects/demo", json={"source": GOOD})
    assert client.put("/api/projects/DEMO", json={"source": BAD}).status_code == 409
    assert client.get("/api/projects/demo").json()["source"] == GOOD


def test_delete(client, tmp_path):
    client.put("/api/projects/demo", json={"source": GOOD})
    assert client.delete("/api/projects/demo").status_code == 204
    assert [path.name for path in tmp_path.iterdir()] == ["projects.db"]


@pytest.mark.parametrize("name", ["..%5Cevil", "CON", "a.b", " demo", "x" * 65])
def test_unsafe_project_names_are_refused(client, name):
    assert client.put(f"/api/projects/{name}", json={"source": GOOD}).status_code == 400
