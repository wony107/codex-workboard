def test_save_conflict_backup(client):
    b = client.get("/api/board").json()
    b["tasks"].append(dict(title="Test", notes=[], state=0, done=False))
    assert client.put("/api/board", json=b).status_code == 200
    assert client.put("/api/board", json=b).status_code == 409
    from backend import task_manager as db

    assert list((db.DATA / "backups").glob("*.json"))
    assert client.get("/api/board").json()["tasks"][0]["title"] == "Test"


def test_no_remote(client):
    assert (
        client.get("/api/board", headers={"origin": "https://example.org"}).status_code
        == 403
    )
    assert client.get("/api/board", headers={"host": "elsewhere"}).status_code == 403
    assert client.get("/data/tasks.json").status_code == 404


def test_settings(client):
    config = client.get("/api/config").json()
    assert client.put("/api/config", json=config["settings"]).status_code == 200
    assert (
        client.put("/api/config", json=dict(model="unknown", effort="test")).status_code
        == 400
    )
