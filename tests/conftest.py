from pathlib import Path
from tempfile import TemporaryDirectory
import pytest
from fastapi.testclient import TestClient
from backend import task_manager as db, sync_service as sync
from backend.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA", tmp_path)
    sync.pending.clear()
    return TestClient(
        app, base_url="http://127.0.0.1:18743", headers={"X-Workboard": "1"}
    )


@pytest.fixture
def tmp_path():
    with TemporaryDirectory(prefix="board-test-") as folder:
        yield Path(folder)
