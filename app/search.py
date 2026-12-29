"""Persistent lexical search and optional Qdrant retrieval."""
import os
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from uuid import uuid4

from app.config import get_settings
from app.ingestion.loaders import load_manifest, load_source
from app.schemas import Chunk, RetrievedChunk


def chunks(section, size, overlap):
    text = section.text
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            floor = start + max(size // 2, overlap + 1)
            split = text.rfind("\n", floor, end)
            if split < 0:
                split = text.rfind(" ", floor, end)
            if split > start:
                end = split
        part = text[start:end].strip()
        if part:
            yield Chunk.create(part, section.metadata)
        if end == len(text):
            break
        start = end - overlap


def passage(c):
    return f"{c.metadata.doc_name} {c.metadata.section or ''}\n{c.text}"


@lru_cache
def models():
    from sentence_transformers import SentenceTransformer, CrossEncoder
    from qdrant_client import QdrantClient

    s = get_settings()
    key = s.qdrant_api_key
    return (QdrantClient(url=s.qdrant_url, api_key=key.get_secret_value() if key else None),
            SentenceTransformer(s.embedding_model), CrossEncoder(s.reranker_model))


def index_path():
    return get_settings().index_dir / "docs.sqlite"


def ingest():
    s = get_settings()
    docs = {}
    for source in load_manifest():
        sections = load_source(source)
        if not sections:
            raise ValueError(f"No content in {source.file_name}")
        for section in sections:
            for c in chunks(section, s.chunk_size, s.chunk_overlap):
                docs[c.chunk_id] = c
    if not docs:
        raise ValueError("Empty corpus")
    generation = uuid4().hex
    if s.hybrid:
        from qdrant_client import models as qm
        client, encoder, _ = models()
        if not client.collection_exists(s.qdrant_collection):
            client.create_collection(s.qdrant_collection, vectors_config=qm.VectorParams(
                size=s.embedding_dim, distance=qm.Distance.COSINE))
        items = list(docs.values())
        for i in range(0, len(items), 64):
            batch = items[i:i+64]
            vectors = encoder.encode([passage(c) for c in batch], normalize_embeddings=True)
            client.upsert(s.qdrant_collection, points=[
                qm.PointStruct(id=c.chunk_id, vector=v.tolist(), payload=c.model_dump())
                for c, v in zip(batch, vectors)], wait=True)
    temp = index_path().with_suffix("." + generation)
    try:
        with closing(sqlite3.connect(temp)) as db:
            db.execute("CREATE VIRTUAL TABLE docs USING fts5(id UNINDEXED, heading, body, original UNINDEXED)")
            db.executemany("INSERT INTO docs VALUES(?,?,?,?)", (
                (c.chunk_id, c.metadata.section or c.metadata.doc_name, c.text, c.model_dump_json())
                for c in docs.values()))
            db.commit()
        os.replace(temp, index_path())
    finally:
        temp.unlink(missing_ok=True)
    return len(docs)


STOP = set("the for and why what how does can are our this that with from error errors vast please help not".split())


def search(question, mode=None):
    s = get_settings()
    mode = mode or ("reranked" if s.hybrid else "bm25")
    terms = set(re.findall(r"[a-z0-9]{3,}", question.lower())) - STOP
    code = re.search(r"\b\d{3}\b", question)
    if code and re.search(r"vast|error|ima", question, re.I):
        terms = {code[0]}
    if not terms:
        terms = {"vast"}
    match = " OR ".join(f'"{t}"' for t in sorted(terms))
    hits = {}
    with closing(sqlite3.connect(index_path().resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if mode != "dense":
            rows = db.execute("""SELECT original,bm25(docs,0,5,1) AS score
                FROM docs WHERE docs MATCH ? ORDER BY score LIMIT ?""",
                (match, s.bm25_top_k))
            for rank, (raw, score) in enumerate(rows, 1):
                c = Chunk.model_validate_json(raw)
                hits[c.chunk_id] = RetrievedChunk(chunk=c, bm25_rank=rank, bm25_score=-score)
        if mode != "bm25":
            client, encoder, reranker = models()
            vector = encoder.encode(question, normalize_embeddings=True).tolist()
            points = client.query_points(s.qdrant_collection, query=vector, limit=s.dense_top_k).points
            for rank, point in enumerate(points, 1):
                row = db.execute("SELECT original FROM docs WHERE id=?", (str(point.id),)).fetchone()
                if row:
                    hit = hits.setdefault(str(point.id), RetrievedChunk(chunk=Chunk.model_validate_json(row[0])))
                    hit.dense_rank, hit.dense_score = rank, point.score
    for h in hits.values():
        h.rrf_score = sum(1 / (s.rrf_k + r) for r in (h.bm25_rank, h.dense_rank) if r)
    ranked = sorted(hits.values(), key=lambda h: -h.rrf_score)[:s.rerank_top_n]
    if ranked and mode == "reranked":
        scores = reranker.predict([(question, passage(h.chunk)) for h in ranked])
        for h, score in zip(ranked, scores):
            h.rerank_score = float(score)
        ranked.sort(key=lambda h: -h.rerank_score)
    return ranked[:s.final_top_k]


if __name__ == "__main__":
    print("Indexed", ingest(), "chunks")
