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


def index(*, linked=(), wanted=None, since=None):
    titles = HOME / "session_index.jsonl"
    names = dict(linked)
    for entry in records(titles) if titles.is_file() else ():
        uid = entry.get("id", "")
        if re.fullmatch(UUID, uid) and entry.get("thread_name"):
            names[uid] = entry["thread_name"]
    if wanted is not None:
        names = {uid: names[uid] for uid in wanted if uid in names}
    if not names:
        return {}
    files = paths(set(names))
    now = datetime.now(timezone.utc)
    result = {}
    for uid, title in names.items():
        file = files.get(uid)
        if since and not has_activity(file, since, now):
            continue
        if not file:
            result[uid] = mask(title)
            continue
        meta = next(records(file), {}).get("payload", {})
        result[uid] = mask(title, project_names(meta.get("cwd", "")))
    return result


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


def event_time(event):
    try:
        stamp = datetime.fromisoformat(event["timestamp"])
    except (KeyError, ValueError, TypeError):
        return None
    return stamp.astimezone(timezone.utc) if stamp.tzinfo else None


def has_activity(file, since, now):
    # A modified session may contain only tool output or bookkeeping events.
    if not file or file.stat().st_mtime < since.timestamp() - 2:
        return False
    for event in records(file):
        if event.get("type") != "response_item" or not event.get("timestamp"):
            continue
        stamp = event_time(event)
        if stamp and since < stamp <= now:
            entry = visible(event)
            if entry and not SECRET.search(entry[1][:2500]):
                return True
    return False


def read_messages(ids, titles, *, cursors=None, days=0, windows=None):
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
        until, skip = now, 0
        if windows is not None:
            window = windows[uid]
            after = datetime.fromisoformat(window["first"]) - timedelta(microseconds=1)
            until = min(now, datetime.fromisoformat(window["last"]))
            skip = window["skip"]
        names = []
        for event in records(files[uid]):
            if event.get("type") == "session_meta":
                names = project_names(event.get("payload", {}).get("cwd", ""))
                continue
            entry = visible(event)
            if not entry or not event.get("timestamp"):
                continue
            stamp = event_time(event)
            if stamp and (after is None or stamp > after) and stamp <= until:
                role, text = entry
                if cursors is not None:
                    text = text[:2500]
                if SECRET.search(text):
                    continue
                if skip and stamp.isoformat() == window["first"]:
                    skip -= 1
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


def collect(ids, cursors, days, titles, windows=None):
    if not ids:
        return dict(messages=[], missing=[], remaining=0, unfinished={})
    messages, missing = read_messages(ids, titles, cursors=cursors, days=days, windows=windows)
    batch, size = [], 0
    for item in messages:
        if len(batch) >= 100 or size + len(item["text"]) > 36000:
            break
        item["source"] = len(batch)
        batch.append(item)
        size += len(item["text"])
    rest = messages[len(batch):]
    unfinished = {}
    for m in rest:
        window = unfinished.setdefault(m["uid"], dict(first=m["time"], skip=0))
        window["last"] = m["time"]
    # Messages can share a timestamp on either side of a batch boundary.
    for uid, window in unfinished.items():
        previous = (windows or {}).get(uid)
        if previous and previous["first"] == window["first"]:
            window["skip"] = previous["skip"]
        window["skip"] += sum(
            m["uid"] == uid and m["time"] == window["first"] for m in batch
        )
    return dict(messages=batch, missing=missing, remaining=len(rest), unfinished=unfinished)
