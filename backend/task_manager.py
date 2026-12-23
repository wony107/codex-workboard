from datetime import datetime
from hashlib import sha256
from pathlib import Path
from threading import RLock
import json
import os
import uuid
from fastapi import HTTPException
from .schemas import Task

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("WORKBOARD_DATA", ROOT / "data"))
LOCK = RLock()


def read(name, default):
    path = DATA / (name + ".json")
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(name, value):
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / (name + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def board():
    with LOCK:
        tasks = [
            Task.model_validate(t).model_dump(mode="json") for t in read("tasks", [])
        ]
        version = sha256(json.dumps(tasks, sort_keys=True).encode()).hexdigest()
        return dict(tasks=tasks, version=version)


def check(version):
    current = board()
    if version != current["version"]:
        raise HTTPException(409, "다른 창에서 수정한 내용이 있어요. 새로고침하세요.")
    return current


def update(version, tasks):
    with LOCK:
        current = check(version)
        clean = [Task.model_validate(t).model_dump(mode="json") for t in tasks]
        if clean != current["tasks"]:
            write(
                "backups/" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"),
                current["tasks"],
            )
            write("tasks", clean)
            for old in sorted((DATA / "backups").glob("*.json"))[:-50]:
                old.unlink(missing_ok=True)
        return board()
