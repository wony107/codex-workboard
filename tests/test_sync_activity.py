from datetime import datetime, timedelta, timezone
import json
from unittest.mock import Mock
from uuid import uuid4

from backend import sync_service as sync
from backend.schemas import Suggestions


def write_session(folder, events):
    uid = str(uuid4())
    folder.mkdir(exist_ok=True)
    (folder / (uid + ".jsonl")).write_text(
        "\n".join(json.dumps(event) for event in events), encoding="utf8"
    )
    return uid


def message(stamp, text, role="user", phase=None):
    return dict(type="response_item", timestamp=stamp.isoformat(), payload=dict(
        type="message", role=role, phase=phase, content=[dict(text=text)]))


def link(client, ids):
    board = client.get("/api/board").json()
    board["tasks"] = [dict(title="Test", state=0, notes=[], done=False,
                           links=[[uid, str(i)] for i, uid in enumerate(ids)])]
    client.put("/api/board", json=board).raise_for_status()


def test_last_sync_filters_threads_without_widening_period(client, tmp_path, monkeypatch):
    monkeypatch.setattr(sync.reader, "HOME", tmp_path)
    folder = tmp_path / "sessions"
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=6)
    old = now - timedelta(days=2)
    active = write_session(folder, [
        message(old, "old"), message(now, "answer", "assistant"),
        message(now + timedelta(days=1), "future")])
    idle = write_session(folder, [
        message(cutoff, "boundary"), message(now, "progress", "assistant", "commentary"),
        message(now, "internal", "developer"), message(now, "password=example"),
        dict(type="event_msg", timestamp=now.isoformat(), payload={})])
    other = write_session(folder, [message(now, "not selected")])
    link(client, [active, idle, other])
    initial = {"events": [{"time": cutoff.isoformat()}],
               "cursors": {active: cutoff.isoformat()}}
    sync.db.write("sync_history", initial)
    ask = Mock()
    monkeypatch.setattr(sync.cli, "ask", ask)
    assert set(client.get("/api/threads").json()) == {active, other}
    for days, expected in [(0, ["answer"]), (1, ["answer"]), (7, ["old", "answer"])]:
        scan = client.post("/api/scan", json=dict(threads=[idle, active], days=days)).json()
        assert [m["text"] for m in scan["messages"]] == expected
        assert scan["excluded"] == 1
    query = dict(threads=[idle], days=30)
    scan = client.post("/api/scan", json=query).json()
    assert not scan["messages"]
    query["fingerprint"] = scan["fingerprint"]
    assert not client.post("/api/analyze", json=query).json()["changes"]
    ask.assert_not_called()
    assert sync.history() == initial


def test_first_sync_and_continuation(client, tmp_path, monkeypatch):
    monkeypatch.setattr(sync.reader, "HOME", tmp_path)
    folder = tmp_path / "sessions"
    now = datetime.now(timezone.utc)
    uid = write_session(folder, [message(now - timedelta(days=9), "outside")] + [
        message(now - timedelta(minutes=i), str(i)) for i in range(101, 0, -1)])
    link(client, [uid])
    monkeypatch.setattr(sync.cli, "ask", Mock(return_value=Suggestions(changes=[])))
    query = dict(threads=[uid])
    for expected, first in [(100, "101"), (1, "1")]:
        query["resume"] = expected == 1
        scan = client.post("/api/scan", json=query).json()
        assert len(scan["messages"]) == expected
        assert scan["messages"][0]["text"] == first
        result = client.post("/api/analyze", json=dict(query, fingerprint=scan["fingerprint"])).json()
        assert uid in client.get("/api/threads", params={"resume": query["resume"]}).json()
        if query["resume"]:
            assert not client.get("/api/threads").json()
        client.post("/api/commit", json=dict(token=result["token"], selected=[])).raise_for_status()
    assert not client.get("/api/threads").json()
    assert not client.post("/api/scan", json=dict(query, days=30, resume=False)).json()["messages"]


def test_activity_during_review_and_unlinked_index(client, tmp_path, monkeypatch):
    monkeypatch.setattr(sync.reader, "HOME", tmp_path)
    folder = tmp_path / "sessions"
    now = datetime.now(timezone.utc)
    uid = write_session(folder, [message(now - timedelta(minutes=5), "before")])
    (tmp_path / "session_index.jsonl").write_text(
        json.dumps(dict(id=uid, thread_name="Example")), encoding="utf8")
    monkeypatch.setattr(sync.cli, "ask", Mock(return_value=Suggestions(changes=[])))
    q = dict(threads=[uid])
    scan = client.post("/api/scan", json=q).json()
    result = client.post("/api/analyze", json=dict(q, fingerprint=scan["fingerprint"])).json()
    assert not sync.history()["events"]
    with (folder / (uid + ".jsonl")).open("a", encoding="utf8") as stream:
        stream.write("\n" + json.dumps(message(datetime.now(timezone.utc), "during")))
    client.post("/api/commit", json=dict(token=result["token"], selected=[])).raise_for_status()
    assert client.get("/api/threads").json() == {uid: "Example"}
    scan = client.post("/api/scan", json=q).json()
    assert [m["text"] for m in scan["messages"]] == ["during"]


def test_resume_keeps_original_bounds_and_handles_equal_times(client, tmp_path, monkeypatch):
    monkeypatch.setattr(sync.reader, "HOME", tmp_path)
    folder = tmp_path / "sessions"
    stamp = datetime.now(timezone.utc) - timedelta(days=10)
    uid = write_session(folder, [message(stamp, str(i)) for i in range(101)])
    link(client, [uid])
    monkeypatch.setattr(sync.cli, "ask", Mock(return_value=Suggestions(changes=[])))
    query = dict(threads=[uid], days=30)
    scan = client.post("/api/scan", json=query).json()
    result = client.post("/api/analyze", json=dict(query, fingerprint=scan["fingerprint"])).json()
    client.post("/api/commit", json=dict(token=result["token"], selected=[])).raise_for_status()
    with (folder / (uid + ".jsonl")).open("a", encoding="utf8") as stream:
        stream.write("\n" + json.dumps(message(datetime.now(timezone.utc), "new")))
    resume = dict(threads=[uid], resume=True)
    scan = client.post("/api/scan", json=resume).json()
    assert [m["text"] for m in scan["messages"]] == ["100"]
    result = client.post("/api/analyze", json=dict(resume, fingerprint=scan["fingerprint"])).json()
    client.post("/api/commit", json=dict(token=result["token"], selected=[])).raise_for_status()
    assert uid in client.get("/api/threads").json()
    assert not client.get("/api/threads?resume=true").json()
