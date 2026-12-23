"""Reduce accidental disclosure before displaying or sending conversation excerpts."""

import re
from pathlib import Path

SECRET = re.compile(
    r"(?i)(password|passwd|token|api[_ -]?key|secret|authorization|credential|private key|인증키|비밀번호|액세스키|access.key|bearer\s+|sk-[\w-]{12,}|AKIA[A-Z0-9]{16})"
)
IDENTIFIER = re.compile(
    r"(?i)(?:https?://\S+|[\w.+-]+@[\w.-]+\.\w+|[A-Z]:[\\/][^\n]+|/(?:home|users)/[^\n]+|(?:\d{1,3}\.){3}\d{1,3}|[a-z0-9_-]+\.(?:co\.kr|com|net|org)\b|\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b)"
)


def mask(value, names=()):
    if isinstance(value, dict):
        return {k: mask(v, names) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask(v, names) for v in value]
    if not isinstance(value, str):
        return value
    if SECRET.search(value):
        return "[민감 정보 생략]"
    text = IDENTIFIER.sub("[식별 정보 생략]", value)
    for name in (Path.home().name, *names):
        if len(name) > 2:
            text = re.sub(re.escape(name), "[비공개]", text, flags=re.I)
    return text


def project_names(folder):
    parts = Path(folder).parts[-2:]
    return [
        s
        for part in parts
        for s in [part, *re.split(r"[_\s.-]", part)]
        if len(s) >= 3
        and not s.isdigit()
        and s.lower()
        not in {"desktop", "codes", "projects", "data", "model", "inference", "paper"}
    ]
