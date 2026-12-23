"""Start one local board server and open a browser app window."""

from pathlib import Path
import json
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:18743/"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def running():
    try:
        with OPENER.open(URL + "health", timeout=0.6) as r:
            return json.load(r).get("app") == "codex-workboard"
    except (OSError, ValueError):
        return False


def serve():
    import uvicorn
    from backend.main import app

    server = uvicorn.Server(
        uvicorn.Config(
            app, host="127.0.0.1", port=18743, access_log=False, log_config=None
        )
    )
    app.state.server = server
    server.run()


def launch():
    if not running():
        logs = ROOT / "data"
        logs.mkdir(exist_ok=True)
        with (logs / "server.log").open("ab") as log:
            proc = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "--serve"],
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        for _ in range(100):
            time.sleep(0.15)
            if running():
                break
            if proc.poll() is not None:
                break
        if not running():
            raise RuntimeError(
                "서버 시작 실패. 포트 18743과 data/server.log를 확인하세요."
            )
    target = URL
    bridge = ROOT / "data" / "migration.json"
    if not bridge.exists() and len(sys.argv) == 3 and sys.argv[1] == "--import":
        old = Path(sys.argv[2])
        if old.is_file() and old.suffix.lower() == ".html":
            target = old.resolve().as_uri() + "#workboard-import"
    for key in ("ProgramFiles", "LOCALAPPDATA", "ProgramFiles(x86)"):
        chrome = Path(os.environ.get(key, "")) / "Google/Chrome/Application/chrome.exe"
        if chrome.is_file():
            subprocess.Popen([str(chrome), "--app=" + target])
            return
    webbrowser.open(target)


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve()
    else:
        try:
            launch()
        except Exception as exc:
            if os.name == "nt":
                import ctypes

                ctypes.windll.user32.MessageBoxW(0, str(exc), "Workboard", 16)
            else:
                raise
