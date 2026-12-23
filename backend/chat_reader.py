"""Read only visible user and final assistant messages from selected local threads."""

from pathlib import Path
from datetime import datetime, timezone, timedelta
import json
import re
from .schemas import UUID
from .privacy import mask, project_names, SECRET

HOME = Path.home() / ".codex"


def records(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def index():
    titles = HOME / "session_index.jsonl"
    if not titles.is_file():
        return {}
    names = {}
    for entry in records(titles):
        uid = entry.get("id", "")
        if re.fullmatch(UUID, uid) and entry.get("thread_name"):
            names[uid] = entry["thread_name"]
    for uid, file in paths(set(names)).items():
        meta = next(records(file), {}).get("payload", {})
        names[uid] = mask(names[uid], project_names(meta.get("cwd", "")))
    return names


def paths(ids):
    found = {}
    for path in (HOME / "sessions").rglob("*.jsonl"):
        uid = path.stem[-36:]
        if uid in ids and re.fullmatch(UUID, uid):
            found[uid] = path
    return found


def visible(event):
    p = event.get("payload", {})
    if event.get("type") != "response_item" or p.get("type") != "message":
        return
    role = p.get("role")
    if role not in ("user", "assistant") or p.get("phase") == "commentary":
        return
    text = "\n".join(x.get("text", "") for x in p.get("content", [])).strip()
    text = text.split("## My request for Codex:")[-1].strip()
    if not text or text.startswith(
        (
            "<environment_context>",
            "<turn_aborted>",
            "<permissions",
            "<skill>",
            "# AGENTS.md",
            "<user_instructions>",
            "<subagent_",
        )
    ):
        return
    if re.search(
        r"(?i)(?:password|secret|token|api[_-]?key)\s*[:=]|sk-[\w-]{15,}|BEGIN .*PRIVATE KEY",
        text,
    ):
        return
    return role, text


def read_messages(ids, titles, *, cursors=None, days=0):
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days or 7) if days or cursors is not None else None
    messages, missing = [], []
    files = paths(set(ids))
    for uid in dict.fromkeys(ids):
        if uid not in files:
            missing.append(titles.get(uid, uid))
            continue
        after = (
            start
            if cursors is None or days or uid not in cursors
            else datetime.fromisoformat(cursors[uid])
        )
        names = []
        for event in records(files[uid]):
            if event.get("type") == "session_meta":
                names = project_names(event.get("payload", {}).get("cwd", ""))
                continue
            entry = visible(event)
            if not entry or not event.get("timestamp"):
                continue
            stamp = datetime.fromisoformat(event["timestamp"])
            if (after is None or stamp > after) and stamp <= now:
                role, text = entry
                if cursors is not None:
                    text = text[:2500]
                if SECRET.search(text):
                    continue
                text = mask(text, names)
                messages.append(
                    dict(
                        uid=uid,
                        name=mask(titles.get(uid, "대화"), names),
                        role=role,
                        text=text,
                        time=stamp.isoformat(),
                    )
                )
    messages.sort(key=lambda m: m["time"])
    return messages, missing


def collect(ids, cursors, days, titles):
    messages, missing = read_messages(ids, titles, cursors=cursors, days=days)
    batch, size = [], 0
    for item in messages:
        if len(batch) >= 100 or size + len(item["text"]) > 36000:
            break
        item["source"] = len(batch)
        batch.append(item)
        size += len(item["text"])
    return dict(messages=batch, missing=missing, remaining=len(messages) - len(batch))
