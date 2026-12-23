import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from fastapi import HTTPException
from .task_manager import ROOT, read
from .schemas import Settings
from . import usage


def executable():
    path = shutil.which("codex.exe") or shutil.which("codex")
    matches = list(
        (Path.home() / ".vscode/extensions").glob("openai.chatgpt-*/bin/*/codex.exe")
    )
    if not matches and path and Path(path).suffix.lower() not in (".cmd", ".bat"):
        return path
    if not matches:
        raise HTTPException(
            503, "Codex CLI를 찾을 수 없어요. VS Code Codex 확장을 확인하세요."
        )
    return str(max(matches, key=lambda p: p.stat().st_mtime))


def models():
    try:
        cache = Path.home() / ".codex/models_cache.json"
        entries = json.loads(cache.read_text(encoding="utf8"))["models"]
        result = {
            m["slug"]: [v["effort"] for v in m["supported_reasoning_levels"]]
            for m in entries
            if m.get("visibility") == "list" and m.get("supported_reasoning_levels")
        }
        if result:
            return result
    except (OSError, KeyError, ValueError):
        pass
    return {"gpt-6.3-astra": ["low", "medium", "high"]}


def settings():
    options = models()
    s = Settings(**read("settings", {}))
    if s.model not in options:
        s.model = next(iter(options))
    if s.effort not in options[s.model]:
        s.effort = options[s.model][0]
    return s


def ask(template, data, output):
    cfg = settings()
    prompt = (ROOT / "prompts" / (template + ".md")).read_text(encoding="utf8")
    payload = prompt + "\n\nDATA\n" + json.dumps(data, ensure_ascii=False)
    schema = output.model_json_schema()
    for node in [schema, *schema.get("$defs", {}).values()]:
        node["additionalProperties"] = False
    with tempfile.TemporaryDirectory(prefix="wb-ai-") as temp:
        folder = Path(temp)
        spec, dest = folder / "format.json", folder / "answer.json"
        spec.write_text(json.dumps(schema, ensure_ascii=False), encoding="utf8")
        cmd = [
            executable(),
            "exec",
            "--json",
            "--web-search",
            "disabled",
            "--ephemeral",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "--no-subagents",
            "--no-read-memories",
            "--model",
            cfg.model,
            "--effort",
            cfg.effort,
            "--output-schema",
            str(spec),
            "-o",
            str(dest),
            "-",
        ]
        stdout = None
        success = False
        try:
            result = subprocess.run(
                cmd,
                cwd=temp,
                input=payload.encode("utf8"),
                capture_output=True,
                timeout=210,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            stdout = result.stdout
            if result.returncode or not dest.exists():
                raise HTTPException(
                    502, "Codex 실행 실패. 로그인, 사용량과 모델을 확인하세요."
                )
            answer = output.model_validate_json(dest.read_bytes())
            success = True
            return answer
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout
            raise HTTPException(504, "Codex 응답 지연. 대화 수를 줄여보세요.")
        except (OSError, ValueError):
            raise HTTPException(
                502, "Codex 응답을 확인할 수 없어요. CLI 설정을 확인하세요."
            )
        finally:
            usage.record(template, data, cfg, stdout, success)
