from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from . import task_manager as db, codex_client, sync_service, markdown, usage
from .schemas import Board, Settings, Query, Approval, DraftPreview, DraftRequest

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def local_only(request: Request, call_next):
    host = request.headers.get("host")
    origin = request.headers.get("origin")
    if (
        host != "127.0.0.1:18743"
        or (origin and origin != "http://" + host)
        or (
            request.url.path.startswith("/api/")
            and request.headers.get("X-Workboard") != "1"
        )
    ):
        return JSONResponse({}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


@app.get("/health")
def health():
    return {"app": "codex-workboard"}


@app.get("/api/board")
def board():
    return db.board()


@app.put("/api/board")
def replace(body: Board):
    return db.update(body.version, body.tasks)


@app.get("/api/usage")
def token_usage():
    return usage.history()


@app.get("/api/config")
def config():
    return dict(
        settings=codex_client.settings(),
        models=codex_client.models(),
        last=sync_service.history()["events"][-1:],
        events=sync_service.history()["events"][-10:][::-1],
    )


@app.put("/api/config")
def configure(cfg: Settings):
    if cfg.effort not in codex_client.models().get(cfg.model, []):
        raise HTTPException(400, "지원하지 않는 모델 또는 추론 수준이에요.")
    with db.LOCK:
        db.write("settings", cfg.model_dump())
    return config()


@app.get("/api/threads")
def threads(picker: bool = False, resume: bool = False):
    log = sync_service.history()
    titles = sync_service.eligible_threads(db.board()["tasks"], log, resume=resume)
    if picker:
        return dict(titles=titles, remaining=len(log.get("unfinished", {})))
    return titles


@app.post("/api/scan")
def scan(query: Query):
    return sync_service.scan(query)


@app.post("/api/analyze")
def analyze(query: Query):
    return sync_service.analyze(query)


@app.post("/api/commit")
def apply_changes(body: Approval):
    return sync_service.commit(body)


@app.post("/api/markdown/preview")
def preview_draft(body: DraftPreview):
    return markdown.preview(body, body.days)


@app.post("/api/markdown")
def draft(body: DraftRequest):
    return markdown.draft(body)


@app.post("/api/finish-import")
def finish_import():
    db.write("migration", {})
    return {"ok": True}


@app.post("/api/shutdown")
def stop():
    if not hasattr(app.state, "server"):
        raise HTTPException(409, "개발 서버는 터미널에서 종료하세요.")
    app.state.server.should_exit = True
    return {"ok": True}


app.mount("/", StaticFiles(directory=db.ROOT / "frontend", html=True))
