# AdOps Intelligence Agent

An AI troubleshooting assistant for AdTech and video advertising. Describe a problem in plain language ("VAST error 303 on our pre-roll", "my line item is not delivering") and the agent retrieves official technical documentation, reasons over it, and returns a **grounded answer with source citations**. When the documentation does not cover the question, it says so instead of guessing.

> Local mode uses SQLite FTS5 BM25 and cited excerpts. Enable hybrid retrieval and Groq independently for the full architecture below.

## Highlights

| Capability | Status |
|---|---|
| Document ingestion with preserved metadata (document, URL, section, page) | Implemented |
| Section-aware chunking | Implemented |
| Hybrid retrieval: dense (bge-small + Qdrant) + BM25, fused with Reciprocal Rank Fusion | Implemented |
| Cross-encoder reranking | Implemented |
| Stateful LangGraph agent with conditional routing | Implemented |
| Troubleshooting tools (VAST error explainer, checklists) | Implemented |
| Citation validation (every citation must refer to a retrieved chunk) | Implemented |
| FastAPI backend and Streamlit frontend | Implemented |
| Evaluation harness (Recall@K, MRR, lexical overlap, citation validity, latency) | Implemented |
| Docker Compose | Local configuration |

## Architecture

```mermaid
flowchart LR
    subgraph Ingestion["Offline: ingestion"]
        A[PDF / HTML / TXT docs] --> B[Loaders + cleaning]
        B --> C[Section-aware chunking<br/>+ metadata]
        C --> D[bge-small-en-v1.5<br/>embeddings]
        D --> E[(Qdrant<br/>dense vectors + payload)]
        C --> F[(BM25 index<br/>persisted to disk)]
    end

    subgraph Serving["Online: query"]
        U[Streamlit UI] -->|HTTP| API[FastAPI]
        API --> G[LangGraph agent]
        G --> H[Hybrid retriever<br/>dense + BM25 + RRF]
        H --> E
        H --> F
        H --> R[Cross-encoder reranker]
        G --> T[Troubleshooting tools]
        G --> L[Groq LLM]
        G --> V[Citation validator]
    end

    API -->|ingest / sources| B
```

## RAG pipeline

1. **Load.** PDF, HTML and Markdown/text files are parsed into sections. Navigation, footers, repeated page headers and tables of contents are filtered heuristically. Each section keeps its document title, source URL, heading path and page number.
2. **Chunk.** Sections are split into chunks of about 1000 characters at line boundaries. Chunk IDs are deterministic (UUID5 of document, page, section and normalised text), so re-ingesting never creates duplicates.
3. **Index.** Chunks are embedded with `BAAI/bge-small-en-v1.5` (384 dimensions) and stored in Qdrant. A BM25 index over the same chunks is persisted to disk.
4. **Retrieve.** For each query, dense and BM25 candidates are retrieved separately and merged with Reciprocal Rank Fusion. RRF needs only ranks, so the two incompatible score scales never have to be normalised.
5. **Rerank.** A lightweight cross-encoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`) rescores the fused top candidates by reading query and chunk together.
6. **Generate.** The LLM (Groq, `openai/gpt-oss-120b`) answers only from the retrieved chunks and cites them.
7. **Validate.** Citations are checked against the retrieved set. Invalid citations trigger one retry, then a safe fallback answer.

## Run locally

After initial setup, run `./start.ps1` in PowerShell and open http://127.0.0.1:8501. This starts the local API in the background if needed and runs Streamlit in the terminal. The API stays running when Streamlit stops.

Use Python 3.12 with SQLite FTS5. From the repository root in PowerShell, run

```powershell
python -m venv .venv
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# For each blank ADOPS key in .env, generate a separate value with this command
python -c "import secrets; print(secrets.token_hex(32))"
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m app.search
.venv/Scripts/python -m uvicorn app.api:app
```

In a second terminal run `.venv/Scripts/python -m streamlit run frontend/main.py`.
Open http://localhost:8501 or the API explorer at http://localhost:8000/docs.
Set ADOPS_API_KEY and ADOPS_ADMIN_KEY to distinct random values of at least 32 characters.
Streamlit uses the reader key server-side. Leave the admin key blank to disable HTTP ingestion.
Send the reader key in the `Authorization: Bearer <key>` header for questions and sources.
Only the admin key can rebuild the index. Health is public. Each API process allows
20 questions, 60 source listings and 2 rebuilds per rolling minute across all callers.
For public deployments use HTTPS, protect Streamlit with DEMO_PASSWORD and enforce
shared limits and request size caps at the proxy. Restart both services after key changes.

POST /ask accepts `{"question":"VAST error 303"}`. GET /health reports local index presence.
GET /sources lists the manifest. POST /ingest rebuilds the index from data/raw.

## Optional services

Copy .env.example to .env only if you have no existing configuration.

- Set GENERATE=true and supply GROQ_API_KEY to send questions and retrieved passages to Groq.
- For semantic search install requirements-models.txt with pip, start Qdrant at QDRANT_URL, and set HYBRID=true. Initial model loading requires internet access. Rebuild the index after enabling hybrid mode or changing models. Use a dedicated collection per corpus and model.
- Restart the API after configuration changes. Keep Qdrant private. Redaction covers common credentials, URLs, emails, IPv4 addresses and long numbers. Omit confidential data because pattern matching can miss it.

For Docker, run `docker compose up --build` then run `docker compose exec api python -m app.search` to build the index.
For hybrid Docker set HYBRID=true in .env and use `docker compose --profile hybrid up --build`.
If a local index already exists, POST /ingest to populate the container's Qdrant volume.
Documents are mounted from data and excluded from image builds. Check manifest license notes before sharing.

## Agent workflow

LangGraph routes unrelated or unclear questions directly to a clarification.
Domain questions retrieve evidence. VAST codes filter results to exact numbers.
Local delivery and integration answers extract checklist steps where available.
With generation enabled, every generated step needs an in-range source ID. Malformed
answers retry up to MAX_GENERATION_RETRIES before falling back to excerpts.
A valid ID alone cannot establish factual support.

## Verification

After indexing the bundled corpus, run

```powershell
.venv/Scripts/python -m unittest discover -s tests -v
.venv/Scripts/python -m eval.run
```

The five-question regression set measures expected document rank, retrieval time,
citation ID validity and word overlap with cited passages. Word overlap is a proxy
only. Review generated claims against sources for semantic faithfulness.
Hybrid mode also benchmarks dense, fused and reranked retrieval separately.

## Temporary password-protected Docker demo

Configure the reader key as above. From PowerShell with Docker Desktop running, use

```powershell
$env:DEMO_PASSWORD = [guid]::NewGuid().ToString("N")
$env:DEMO_PASSWORD
docker compose -f compose.demo.yml up -d --build
ssh -T -o IdentityFile=none -o ServerAliveInterval=30 -R 80:127.0.0.1:8502 nokey@localhost.run -- --output json
```

Open the HTTPS address shown by localhost.run or http://127.0.0.1:8502.
Share the password privately with authorized viewers. This demo uses local retrieval
and a separate index. The API has no published host port. The temporary address depends
on Docker, this computer and its internet connection. The free URL rotates. Keep the SSH process running.

To close the link immediately, press Ctrl+C in the SSH terminal.
To remove the demo containers in the same shell, run
`docker compose -f compose.demo.yml down`. In a fresh shell, set DEMO_PASSWORD
first to satisfy Compose configuration validation.
