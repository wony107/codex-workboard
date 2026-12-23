from collections import defaultdict, deque
import hashlib
import json

from fastapi import HTTPException
from . import chat_reader, codex_client
from .schemas import Document
from .privacy import mask
from .sync_service import conversation_context, STATES

HEADINGS = {
    "background": "이슈 배경",
    "cause": "발생 이유",
    "process": "진행 과정",
    "result": "최종 결과",
    "follow_up": "후속 작업",
}


def select_messages(messages):
    # Alternate recent outcomes and early context across linked conversations.
    groups = defaultdict(deque)
    for index, message in enumerate(messages):
        groups[message["uid"]].append(index)
    selected = {}
    remaining = 96000
    clipped = 0
    latest = True
    while groups and remaining > 100 and len(selected) < 200:
        limit = min(12000, max(100, remaining // len(groups)))
        for uid, queue in list(groups.items()):
            index = queue.pop() if latest else queue.popleft()
            message = messages[index]
            if not queue:
                del groups[uid]
            text = message["text"]
            if len(text) > limit:
                marker = "\n[…중략…]\n"
                half = (limit - len(marker)) // 2
                text = text[:half] + marker + text[-half:]
                clipped += 1
            selected[index] = dict(message, text=text)
            remaining -= len(text)
            if remaining <= 100 or len(selected) >= 200:
                break
        latest = not latest
    return [selected[i] for i in sorted(selected)], clipped


def preview(task, days=0):
    titles = dict(task.links) if days != -1 else {}
    messages, missing = chat_reader.read_messages(titles, titles, days=days) if titles else ([], [])
    selected, clipped = select_messages(messages)
    _, threads, excerpts = conversation_context(selected)
    record = task.model_dump(exclude={"links", "state", "days"})
    record["status"] = "완료" if task.done else STATES[0 if task.state == 4 else task.state]
    payload = mask(dict(
        task=record, threads=threads, messages=excerpts,
        omitted=len(messages) - len(selected), clipped=clipped,
        missing_count=len(missing), history_days=days,
    ))
    fingerprint = hashlib.sha256(json.dumps(payload).encode()).hexdigest()
    return dict(payload=payload, fingerprint=fingerprint)


def draft(request):
    data = preview(request.task, request.days)
    if data["fingerprint"] != request.fingerprint:
        raise HTTPException(409, "대화가 바뀌었어요. 전송 내용을 다시 확인하세요.")
    doc = codex_client.ask("markdown", data["payload"], Document)
    sections = ["## " + data["payload"]["task"]["title"]]
    for field, heading in HEADINGS.items():
        body = getattr(doc, field)
        sections.append(f"### {heading}\n\n{body.strip() or '기록에서 확인되지 않음'}")
    return {"markdown": "\n\n".join(sections)}
