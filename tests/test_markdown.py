import json
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock
from uuid import uuid4

from backend import chat_reader, codex_client, markdown
from backend.schemas import Document


def test_linked_history_preview_and_draft(client, tmp_path, monkeypatch):
    monkeypatch.setattr(chat_reader, "HOME", tmp_path)
    folder = tmp_path / "sessions"
    folder.mkdir()
    uid = str(uuid4())
    task = dict(title="예제", state=0, done=True, notes=[],
                links=[[uid, "실험"], [str(uuid4()), "누락"]])
    path = folder / (uid + ".jsonl")

    def event(text, role="user", phase=None):
        return json.dumps(dict(
            type="response_item", timestamp="2020-01-01T00:00:00+00:00",
            payload=dict(type="message", role=role, phase=phase, content=[dict(text=text)]),
        )) + "\n"

    history = (event("기존 조건") + event("중간 보고", "assistant", "commentary")
               + event("password=example") + event("가" * 3000 + "42 ms", "assistant"))
    path.write_text(history, encoding="utf8")
    (folder / (str(uuid4()) + ".jsonl")).write_text(event("unlinked"), encoding="utf8")
    calls = []

    def fake_ask(template, payload, schema):
        calls.append((template, payload, schema))
        return Document(background="배경", cause="미확정", process="#### 측정\n42 ms",
                        result="검증", follow_up="- [ ] 재검토")

    monkeypatch.setattr(codex_client, "ask", fake_ask)
    data = client.post("/api/markdown/preview", json=task).json()
    p = data["payload"]
    assert not calls and p["missing_count"] == 1
    assert uid not in str(p) and p["task"]["status"] == "완료"
    assert p["threads"] == [{"thread": 0, "title": "실험"}]
    assert [m["text"] for m in p["messages"]] == ["기존 조건", "가" * 3000 + "42 ms"]
    request = dict(task=task, fingerprint=data["fingerprint"])
    md = client.post("/api/markdown", json=request).json()["markdown"]
    assert calls == [("markdown", p, Document)]
    assert [s for s in md.splitlines() if s.startswith("### ")] == [
        "### 이슈 배경", "### 발생 이유", "### 진행 과정", "### 최종 결과", "### 후속 작업"
    ]
    assert "#### 측정\n42 ms" in md
    path.write_text(history + event("추가"), encoding="utf8")
    assert client.post("/api/markdown", json=request).status_code == 409
    assert len(calls) == 1
    assert not (tmp_path / "tasks.json").exists()
    assert not (tmp_path / "sync_history.json").exists()


def test_history_limits():
    messages = [dict(uid=i % 2, time=i, text="시작" + "가" * 13000 + "끝") for i in range(300)]
    batch, clipped = markdown.select_messages(messages)
    assert clipped == len(batch)
    assert sum(len(m["text"]) for m in batch) <= 96000
    assert all(m["text"].startswith("시작") and m["text"].endswith("끝") for m in batch)
    assert {0, 1, 298, 299} <= {m["time"] for m in batch}
    short, clipped = markdown.select_messages([dict(m, text="값") for m in messages])
    assert len(short) == 200 and not clipped


def test_task_only(client):
    task = dict(title="Example", state=1, done=False, notes=[])
    payload = client.post("/api/markdown/preview", json=task).json()["payload"]
    assert not payload["threads"] and not payload["messages"]
    assert payload["task"]["status"] == "예정"


def test_draft_ranges(client, tmp_path, monkeypatch):
    monkeypatch.setattr(chat_reader, "HOME", tmp_path)
    uid = str(uuid4())
    folder = tmp_path / "sessions"
    folder.mkdir()
    now = datetime.now(timezone.utc)
    events = [
        dict(type="response_item", timestamp=(now - timedelta(days=d)).isoformat(),
             payload=dict(type="message", role="user", content=[dict(text=str(d))]))
        for d in (40, 10, 3, 0)
    ]
    (folder / (uid + ".jsonl")).write_text("\n".join(map(json.dumps, events)), encoding="utf8")
    task = dict(title="Example", state=1, done=False, notes=[], links=[[uid, "Test"]])
    for days, expected in [(0, 4), (30, 3), (7, 2), (1, 1)]:
        result = client.post("/api/markdown/preview", json=dict(task, days=days)).json()
        assert len(result["payload"]["messages"]) == expected
    request = dict(task=task, fingerprint=result["fingerprint"], days=7)
    assert client.post("/api/markdown", json=request).status_code == 409
    assert client.post("/api/markdown/preview", json=dict(task, days=90)).status_code == 422
    reader = Mock()
    monkeypatch.setattr(chat_reader, "read_messages", reader)
    preview = client.post("/api/markdown/preview", json=dict(task, days=-1)).json()
    assert not preview["payload"]["messages"]
    reader.assert_not_called()
