from backend import sync_service as sync
from backend.schemas import Proposal, Suggestions, Task


def candidate(task=0, status="완료"):
    return Proposal(
        task=task,
        source=0,
        title="New",
        project="Test",
        summary="완료 확인",
        next="",
        status=status,
        quote="작업 완료",
    )


def sample():
    return dict(
        uid="12345678-0000-0000-0000-123456789abc",
        name="Test",
        text="작업 완료",
        source=0,
        time="2026-01-01T00:00:00+00:00",
        role="user",
    )


def test_thread_context_is_scoped_to_current_messages():
    first = sample()
    second = dict(first, uid="00000000-0000-4000-8000-000000000002", source=1)
    missing = "00000000-0000-4000-8000-000000000003"
    task = Task(
        title="Example", state=0, done=False, notes=[],
        links=[(second["uid"], "Old"), (missing, "Hidden")],
    ).model_dump()
    messages = [first, second, dict(first, source=2)]
    payload = sync.payload_for([task, dict(task, links=[])], messages)
    assert payload["threads"] == [
        {"thread": 0, "title": "Test"}, {"thread": 1, "title": "Test"}
    ]
    assert [m["thread"] for m in payload["messages"]] == [0, 1, 0]
    assert [m["source"] for m in payload["messages"]] == [0, 1, 2]
    assert [t["threads"] for t in payload["tasks"]] == [[1], []]
    for value in (first["uid"], second["uid"], missing, "Hidden", "Old"):
        assert value not in str(payload)


def test_thread_title_masking():
    message = dict(sample(), name="Example https://example.org")
    assert sync.payload_for([], [message])["threads"][0]["title"] == "Example [식별 정보 생략]"


def test_closed_and_unsupported():
    m = sample()
    t = Task(title="Test", state=0, done=True, notes=[]).model_dump()
    assert not sync.proposals([t], [m], [candidate()])
    t["done"] = False
    assert not sync.proposals([t], [dict(m, role="assistant")], [candidate()])
    assert not sync.proposals([t], [dict(m, text="작업 중")], [candidate()])
    assert sync.proposals([t], [m], [candidate()])[0]["after"]["done"]


def test_approve_only_selected(client, monkeypatch):
    monkeypatch.setattr(sync.reader, "index", lambda **kwargs: {})
    b = client.get("/api/board").json()
    b["tasks"] = [
        dict(title="Test", state=0, done=False, notes=[]),
        dict(title="Hidden", state=4, done=True, notes=[]),
    ]
    client.put("/api/board", json=b).raise_for_status()
    monkeypatch.setattr(
        sync.reader,
        "collect",
        lambda *a: dict(messages=[sample()], missing=[], remaining=0),
    )
    def analyze(template, payload, output):
        assert payload == scan["payload"]
        return Suggestions(changes=[candidate(), candidate(-1, "예정")])

    monkeypatch.setattr(sync.cli, "ask", analyze)
    q = dict(threads=[])
    scan = client.post("/api/scan", json=q).json()
    assert "Hidden" not in str(scan["payload"])
    assert client.post("/api/analyze", json=q).status_code == 409
    q["fingerprint"] = scan["fingerprint"]
    preview = client.post("/api/analyze", json=q).json()
    assert len(preview["changes"]) == 2
    assert not sync.history()["events"]
    assert not client.get("/api/board").json()["tasks"][0]["done"]
    body = dict(token=preview["token"], selected=[0])
    result = client.post("/api/commit", json=body).json()
    assert len(result["tasks"]) == 2 and result["tasks"][0]["done"]
    assert sync.history()["events"][-1]["applied"] == 1
    assert client.post("/api/commit", json=body).status_code == 409
