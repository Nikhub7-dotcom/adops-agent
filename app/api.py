from collections import defaultdict, deque
from hmac import compare_digest
from time import monotonic
from threading import Lock

from fastapi import Depends, FastAPI, HTTPException, Request

from fastapi.responses import JSONResponse

from app.config import get_settings

from app.agent import Answer, Question, ask
from app.ingestion.loaders import load_manifest
from app.search import index_path, ingest

app = FastAPI(title="AdOps Intelligence Agent")
lock = Lock()


windows = defaultdict(deque)
quota_lock = Lock()


def require_access(route: str, limit: int, admin_only: bool = False):
    def check(request: Request):
        settings = get_settings()
        reader = settings.adops_api_key.get_secret_value().encode()
        admin = settings.adops_admin_key.get_secret_value().encode()
        supplied = request.headers.get("authorization", "").encode()

        def matches(key):
            return len(key.strip()) >= 32 and compare_digest(supplied, b"Bearer " + key)

        is_admin = matches(admin) and admin != reader
        if not is_admin and not matches(reader):
            raise HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})
        if admin_only and not is_admin:
            raise HTTPException(403, "Admin access required")

        with quota_lock:
            now = monotonic()
            recent = windows[route]
            while recent and recent[0] <= now - 60:
                recent.popleft()
            if len(recent) >= limit:
                wait = int(recent[0] + 60 - now) + 1
                raise HTTPException(429, "Rate limit exceeded", headers={"Retry-After": str(wait)})
            recent.append(now)

    return Depends(check)


@app.middleware("http")
async def limit_body(request: Request, call_next):
    if request.method == "POST":
        length = request.headers.get("content-length", "0")
        if (not length.isdecimal() or len(length) > 8 or int(length) > 16384
                or "transfer-encoding" in request.headers):
            return JSONResponse({"detail": "Use Content-Length up to 16 KiB"}, status_code=413)
    return await call_next(request)


@app.get("/health")
def health():
    return {"indexed": index_path().is_file()}


@app.get("/sources", dependencies=[require_access("sources", 60)])
def sources():
    return load_manifest()


@app.post("/ingest", dependencies=[require_access("ingest", 2, admin_only=True)])
def build():
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "Index build in progress")
    try:
        return {"chunks": ingest()}
    finally:
        lock.release()


@app.post("/ask", dependencies=[require_access("ask", 20)])
def query(request: Question) -> Answer:
    if not index_path().is_file():
        raise HTTPException(503, "Build the index with POST /ingest first")
    return ask(request.question.strip())
