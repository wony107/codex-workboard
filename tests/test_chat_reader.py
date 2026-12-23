from backend import chat_reader as chats
from backend.privacy import mask
from datetime import datetime, timezone
import json
import uuid


def event(text, role="user"):
    return dict(
        type="response_item",
        timestamp=datetime.now(timezone.utc).isoformat(),
        payload=dict(type="message", role=role, content=[dict(text=text)]),
    )


def test_only_conversation():
    assert chats.visible(event("test")) == ("user", "test")
    assert not chats.visible(event("instruction", "developer"))
    assert not chats.visible(event("api_key=example"))
    assert not chats.visible(event("reason", "system"))
    assert "example.org" not in mask("example.org")
    assert "private" not in mask("private", ["private"])


def test_cursor(tmp_path, monkeypatch):
    monkeypatch.setattr(chats, "HOME", tmp_path)
    uid = str(uuid.uuid4())
    folder = tmp_path / "sessions"
    folder.mkdir()
    path = folder / (uid + ".jsonl")
    path.write_text(json.dumps(event("done")) + "\n{", encoding="utf8")
    batch = chats.collect([uid], {}, 0, {})
    msg = batch["messages"][0]
    assert not chats.collect([uid], {uid: msg["time"]}, 0, {})["messages"]
