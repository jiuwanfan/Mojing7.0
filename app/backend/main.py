from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import secrets
import sys
from urllib.parse import urlparse

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.routes import APP_VERSION, router
from queue_store import QueueStore
from runtime.events import EventBus
from runtime.paths import ASSETS_DIR, DB_DIR, OUTPUTS_DIR, TRASH_DIR, ensure_runtime_dirs
from runtime.plugins import PluginRegistry
from runtime.worker import Worker
from runtime.upgrade import prepare_data_upgrade

BASE_DIR = Path(__file__).parent
FRONTEND_DIST = (BASE_DIR / "frontend" / "dist") if getattr(sys, "frozen", False) else BASE_DIR.parent / "frontend" / "dist"
STARTED_AT = datetime.now(timezone.utc).isoformat()
SESSION_TOKEN = os.getenv("MOJING_SESSION_TOKEN", "").strip()
SESSION_COOKIE = "mojing_session"


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_runtime_dirs()
    backup_path = prepare_data_upgrade(APP_VERSION)
    if backup_path:
        print(f"MoJing pre-upgrade backup: {backup_path}", flush=True)

    registry = PluginRegistry(BASE_DIR / "plugins")
    registry.load(continue_on_error=True)
    print(f"MoJing plugins directory: {registry.plugin_dir}", flush=True)
    print(f"MoJing loaded plugins ({len(registry.schemas)}): {[schema['id'] for schema in registry.schemas]}", flush=True)
    if registry.load_errors:
        print(f"MoJing plugin load errors: {registry.load_errors}", flush=True)

    events = EventBus()
    queue = QueueStore(DB_DIR / "jobs.sqlite3")
    await queue.init()
    await queue.recover_interrupted_running()

    worker = Worker(queue=queue, registry=registry, events=events, output_dir=OUTPUTS_DIR)
    await worker.start()

    app.state.registry = registry
    app.state.events = events
    app.state.queue = queue
    app.state.worker = worker
    app.state.started_at = STARTED_AT
    yield
    await worker.stop()


app = FastAPI(title="MoJing Local Workflow API", version=APP_VERSION, lifespan=lifespan)
if not SESSION_TOKEN or os.getenv("MOJING_DEV_MODE", "").strip() == "1":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
app.include_router(router)


def _valid_token(value: str | None) -> bool:
    return bool(SESSION_TOKEN and value and secrets.compare_digest(value, SESSION_TOKEN))


def _loopback_origin(origin: str | None) -> bool:
    if not origin:
        return False
    try:
        parsed = urlparse(origin)
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and parsed.hostname in {"127.0.0.1", "localhost"}


def _loopback_host(hostname: str | None) -> bool:
    return (hostname or "").lower().rstrip(".") in {"127.0.0.1", "localhost", "::1"}


@app.middleware("http")
async def local_session_security(request: Request, call_next):
    if not _loopback_host(request.url.hostname):
        return JSONResponse(status_code=400, content={"detail": "Invalid host"})
    if SESSION_TOKEN and request.url.path != "/bootstrap":
        supplied = request.cookies.get(SESSION_COOKIE) or request.headers.get("X-MoJing-Token")
        if not _valid_token(supplied):
            return JSONResponse(status_code=401, content={"detail": "MoJing session is not authorized"})
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
        "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self' ws: wss:; "
        "font-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'",
    )
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/bootstrap", include_in_schema=False)
async def bootstrap_session(token: str = ""):
    if not _valid_token(token):
        return JSONResponse(status_code=401, content={"detail": "Invalid MoJing bootstrap token"})
    response = RedirectResponse(url="/#/", status_code=303)
    response.set_cookie(
        SESSION_COOKIE,
        SESSION_TOKEN,
        httponly=True,
        samesite="strict",
        secure=False,
        max_age=12 * 60 * 60,
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
ASSETS_DIR.mkdir(parents=True, exist_ok=True)
TRASH_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=OUTPUTS_DIR), name="outputs")
app.mount("/assets-data", StaticFiles(directory=ASSETS_DIR), name="assets-data")
app.mount("/trash-data", StaticFiles(directory=TRASH_DIR), name="trash-data")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    if not _loopback_host(websocket.url.hostname):
        await websocket.close(code=1008)
        return
    if SESSION_TOKEN:
        supplied = websocket.cookies.get(SESSION_COOKIE) or websocket.headers.get("X-MoJing-Token")
        if not _valid_token(supplied) or not _loopback_origin(websocket.headers.get("origin")):
            await websocket.close(code=1008)
            return
    await websocket.accept()
    listener = app.state.events.subscribe()
    try:
        while True:
            event = await listener.get()
            await websocket.send_json(event)
    except WebSocketDisconnect:
        app.state.events.unsubscribe(listener)


if (FRONTEND_DIST / "index.html").exists():
    if (FRONTEND_DIST / "assets").exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="frontend-assets")

    @app.get("/{path:path}")
    async def serve_frontend(path: str):
        target = FRONTEND_DIST / path
        if path and target.exists() and target.is_file():
            return FileResponse(target)
        return FileResponse(FRONTEND_DIST / "index.html")
