import json
from pathlib import Path
import subprocess

import pytest
from fastapi import HTTPException
from backend import codex_client as cli, usage
from backend.schemas import Settings, Suggestions


def test_cli_usage(client, monkeypatch):
    def run(cmd, **kwargs):
        assert "--json" in cmd
        Path(cmd[cmd.index("-o") + 1]).write_text('{"changes":[]}', encoding="utf8")
        event = dict(type="turn.completed", usage=dict(
            input_tokens=120, cached_input_tokens=80, output_tokens=24,
            reasoning_output_tokens=10))
        stream = b'noise\n{"type":"item.completed","text":"private"}\n'
        return subprocess.CompletedProcess(cmd, 0, stream + json.dumps(event).encode())

    monkeypatch.setattr(cli, "settings", Settings)
    monkeypatch.setattr(cli, "executable", lambda: "test")
    monkeypatch.setattr(cli.subprocess, "run", run)
    data = dict(messages=["private"], threads=[])
    assert not cli.ask("sync", data, Suggestions).changes
    log = client.get("/api/usage").json()
    assert log["totals"]["sync"] == dict(measured=1, unknown=0, total=144)
    assert log["calls"][0]["tokens"]["cached_input_tokens"] == 80
    assert "private" not in str(log)

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("test", 1)

    monkeypatch.setattr(cli.subprocess, "run", timeout)
    with pytest.raises(HTTPException):
        cli.ask("markdown", dict(data, task={"title": "Example"}), Suggestions)
    log = client.get("/api/usage").json()
    assert log["totals"]["markdown"]["unknown"] == 1
    assert log["calls"][0]["title"] == "Example"
    assert not log["calls"][0]["success"]
    assert log["calls"][0]["tokens"] is None


def test_missing_or_multiple_usage_events():
    assert usage.counts(b'{"type":"turn.completed","usage":{}}') is None
    event = b'{"type":"turn.completed","usage":{"input_tokens":3,"output_tokens":1}}\n'
    assert usage.counts(event * 2) == dict(input_tokens=6, output_tokens=2)
