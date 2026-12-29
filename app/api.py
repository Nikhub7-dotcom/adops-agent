from threading import Lock

from fastapi import FastAPI, HTTPException

from app.agent import Answer, Question, ask
from app.ingestion.loaders import load_manifest
from app.search import index_path, ingest

app = FastAPI(title="AdOps Intelligence Agent")
lock = Lock()


@app.get("/health")
def health():
    return {"indexed": index_path().is_file()}


@app.get("/sources")
def sources():
    return load_manifest()


@app.post("/ingest")
def build():
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "Index build in progress")
    try:
        return {"chunks": ingest()}
    finally:
        lock.release()


@app.post("/ask")
def query(request: Question) -> Answer:
    if not index_path().is_file():
        raise HTTPException(503, "Build the index with POST /ingest first")
    return ask(request.question.strip())
