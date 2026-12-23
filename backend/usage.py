"""Keep local per-call counters without persisting CLI events or prompts."""

from datetime import datetime, timezone
import json
import logging

from . import task_manager as db


def counts(stdout):
    totals = None
    for line in (stdout or b"").splitlines():
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(event, dict) or event.get("type") != "turn.completed":
            continue
        usage = event.get("usage")
        if not isinstance(usage, dict):
            continue
        if not all(type(usage.get(k)) is int and usage[k] >= 0
                   for k in ("input_tokens", "output_tokens")):
            continue
        if totals is None:
            totals = {}
        for key in ("input_tokens", "output_tokens", "cached_input_tokens", "reasoning_output_tokens"):
            value = usage.get(key)
            if type(value) is int and value >= 0:
                totals[key] = totals.get(key, 0) + value
    return totals


def history():
    return db.read("usage", {"totals": {}, "calls": []})


def record(template, data, cfg, stdout, success):
    tokens = counts(stdout)
    call = dict(
        time=datetime.now(timezone.utc).isoformat(), operation=template,
        model=cfg.model, effort=cfg.effort, success=success, tokens=tokens,
        messages=len(data["messages"]), threads=len(data["threads"]),
    )
    if template == "markdown":
        call["title"] = data["task"]["title"]
    try:
        with db.LOCK:
            log = history()
            summary = log["totals"].setdefault(template, dict(measured=0, unknown=0, total=0))
            if tokens is None:
                summary["unknown"] += 1
            else:
                summary["measured"] += 1
                summary["total"] += tokens["input_tokens"] + tokens["output_tokens"]
            log["calls"] = [call, *log["calls"][:199]]
            db.write("usage", log)
    except (OSError, ValueError):
        logging.warning("토큰 사용량 기록을 저장할 수 없습니다.")
