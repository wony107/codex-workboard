from datetime import datetime, timezone
import re
import hashlib
import json
from secrets import token_urlsafe
from fastapi import HTTPException
from . import chat_reader as reader, codex_client as cli, task_manager as db
from .schemas import Suggestions, Task
from .privacy import mask

STATES = ["진행 중", "예정", "대기", "선택", "완료"]
pending = {}


def history():
    return db.read("sync_history", {"cursors": {}, "events": []})


def eligible_threads(tasks, log, wanted=None, resume=False):
    last = log["events"][-1] if log["events"] else None
    since = datetime.fromisoformat(last.get("scanned_at", last["time"])) if last else None
    linked = [
        link for task in tasks if not task["done"] and task["state"] < 3
        for link in task["links"]
    ]
    if resume:
        remaining = log.get("unfinished", {})
        wanted = [uid for uid in remaining if wanted is None or uid in wanted]
        since = None
    return reader.index(linked=linked, wanted=wanted, since=since)


def scan(query):
    tasks = db.board()["tasks"]
    log = history()
    titles = eligible_threads(tasks, log, query.threads, query.resume)
    ids = [uid for uid in query.threads if uid in titles]
    windows = log.get("unfinished", {}) if query.resume else None
    batch = reader.collect(ids, log["cursors"], query.days, titles, windows)
    batch["excluded"] = len(set(query.threads) - set(ids))
    batch["payload"] = payload_for(tasks, batch["messages"])
    batch["fingerprint"] = hashlib.sha256(json.dumps(batch).encode()).hexdigest()
    return batch


def proposals(tasks, messages, changes):
    accepted = []
    used = set()
    existing = {t["title"].strip().casefold() for t in tasks}
    for p in changes:
        if not (0 <= p.source < len(messages)) or not p.summary.strip():
            continue
        m = messages[p.source]
        if not p.quote.strip() or p.quote not in m["text"]:
            continue
        new = p.task == -1
        if new:
            title = p.title.strip()
            if (
                not title
                or title.casefold() in existing
                or m["role"] != "user"
                or p.status == "완료"
                or len(title) > 500
            ):
                continue
            existing.add(title.casefold())
            t = Task(title=title, project=p.project, state=0, notes=[], done=False)
        else:
            if not 0 <= p.task < len(tasks) or tasks[p.task]["done"] or p.task in used:
                continue
            t = Task(**tasks[p.task])
            if p.summary in t.notes:
                continue
            used.add(p.task)
        if p.status == "완료":
            if (
                m["role"] != "user"
                or not re.search(
                    r"완료|마무리|끝냈|끝났|끝남|처리했|했어|했다|됐어|됨|done|completed",
                    p.quote,
                    re.I,
                )
                or re.search(
                    r"[?？]|미완료|완료 예정|아직|안 했|못 했|완료하면|완료되면",
                    p.quote,
                )
            ):
                continue
            t.done = True
            t.result = p.summary
            t.next = ""
        else:
            if p.status != "유지":
                t.state = STATES.index(p.status)
            if p.next:
                t.next = p.next
        if not any(link[0] == m["uid"] for link in t.links):
            t.links.append((m["uid"], m["name"]))
        t.notes.append(p.summary)
        t.info = p.summary[:60]
        accepted.append(
            dict(
                task=p.task,
                after=t.model_dump(mode="json"),
                quote=p.quote,
                chat=m["name"],
                uid=m["uid"],
                time=m["time"],
                role=m["role"],
            )
        )
    return accepted


def conversation_context(messages):
    thread_ids = {}
    threads = []
    excerpts = []
    for m in messages:
        uid = m["uid"]
        if uid not in thread_ids:
            thread_ids[uid] = len(threads)
            threads.append(dict(thread=thread_ids[uid], title=m["name"]))
        excerpt = {k: m[k] for k in ("time", "text", "role")}
        excerpt["source"] = len(excerpts)
        excerpt["thread"] = thread_ids[uid]
        excerpts.append(excerpt)
    return thread_ids, threads, excerpts


def payload_for(tasks, messages):
    thread_ids, threads, excerpts = conversation_context(messages)

    active = [
        dict(
            task=i,
            title=t["title"],
            project=t["project"],
            status=STATES[t["state"]],
            info=t["info"],
            notes=t["notes"][-5:],
            next=t["next"],
            threads=sorted({thread_ids[uid] for uid, _ in t["links"] if uid in thread_ids}),
        )
        for i, t in enumerate(tasks)
        if not t["done"] and t["state"] in [0, 1, 2]
    ]
    return mask(dict(threads=threads, tasks=active, messages=excerpts))


def analyze(query):
    snapshot = db.board()
    scanned_at = datetime.now(timezone.utc).isoformat()
    batch = scan(query)
    if query.fingerprint != batch["fingerprint"]:
        raise HTTPException(409, "대화 내용이 바뀌었어요. 다시 미리보기를 열어 주세요.")
    messages = batch["messages"]
    if not messages:
        return dict(**batch, changes=[], token="")
    tasks = snapshot["tasks"]
    result = cli.ask("sync", batch["payload"], Suggestions)
    changes = proposals(tasks, messages, result.changes)
    changes = [
        c for c in changes if c["task"] == -1 or tasks[c["task"]]["state"] in [0, 1, 2]
    ]
    cursors = {m["uid"]: m["time"] for m in messages}
    token = token_urlsafe()
    with db.LOCK:
        db.check(snapshot["version"])
        if len(pending) >= 10:
            pending.pop(next(iter(pending)))
        pending[token] = (
            snapshot["version"], changes, cursors, scanned_at, batch.get("unfinished", {}), query.resume
        )
    return dict(
        changes=changes, token=token, remaining=batch["remaining"], count=len(messages)
    )


def commit(approval):
    with db.LOCK:
        if approval.token not in pending:
            raise HTTPException(409, "미리보기가 만료됐어요. 다시 분석하세요.")
        version, changes, cursors, scanned_at, unfinished, resume = pending[approval.token]
        tasks = db.check(version)["tasks"]
        chosen = set(approval.selected)
        if not chosen.issubset(range(len(changes))):
            raise HTTPException(400, "선택 항목을 확인하세요.")
        for i, change in enumerate(changes):
            if i in chosen:
                if change["task"] < 0:
                    tasks.append(change["after"])
                else:
                    tasks[change["task"]] = change["after"]
        result = db.update(version, tasks)
        log = history()
        if log["events"]:
            last = log["events"][-1]
            previous = last.get("scanned_at", last["time"])
            scanned_at = previous if resume else max(scanned_at, previous)
        remaining = log.setdefault("unfinished", {})
        for uid, stamp in cursors.items():
            log["cursors"][uid] = max(log["cursors"].get(uid, ""), stamp)
            remaining.pop(uid, None)
        remaining.update(unfinished)
        log["events"] = (
            log["events"]
            + [
                dict(
                    time=datetime.now(timezone.utc).isoformat(),
                    scanned_at=scanned_at,
                    reviewed=len(changes),
                    applied=len(chosen),
                )
            ]
        )[-100:]
        db.write("sync_history", log)
        del pending[approval.token]
        return result
