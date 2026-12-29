"""Verification for Step 1: settings, logging redaction, schemas."""
import logging

from pydantic import ValidationError

from app.config import Settings, get_settings
from app.logging_config import setup_logging
from app.schemas import Chunk, DocumentMetadata, QueryCategory


def main() -> None:
    settings = get_settings()
    setup_logging()
    log = logging.getLogger("check_config")

    print("== Settings ==")
    print("model          :", settings.groq_model)
    print("qdrant_url     :", settings.qdrant_url)
    print("qdrant_api_key :", settings.qdrant_api_key)
    print("groq_api_key   :", settings.groq_api_key)
    print("raw_data_dir   :", settings.raw_data_dir)

    print("\n== Log redaction (the real key must NOT appear below) ==")
    log.info("leak test: %s", settings.groq_api_key.get_secret_value())

    print("\n== Deterministic chunk IDs ==")
    meta = DocumentMetadata(doc_name="vast4.pdf", doc_type="pdf", page=12, section="Error codes")
    a = Chunk.create("Error 303 means no ads", meta)
    b = Chunk.create("Error  303 means   no ads", meta)  # only whitespace differs
    c = Chunk.create("Error 301 means timeout", meta)
    print("a == b (same content):", a.chunk_id == b.chunk_id)
    print("a == c (different)   :", a.chunk_id == c.chunk_id)
    assert a.chunk_id == b.chunk_id and a.chunk_id != c.chunk_id

    print("\n== Validation ==")
    try:
        Settings(groq_api_key="dummy-key", chunk_size=200, chunk_overlap=300)
    except ValidationError as exc:
        print("bad chunk settings rejected:", exc.errors()[0]["msg"])
    try:
        DocumentMetadata(doc_name="x", doc_type="docx")
    except ValidationError:
        print("bad doc_type rejected")

    print("\nCategories:", [c.value for c in QueryCategory])
    print("\nStep 1 OK")


if __name__ == "__main__":
    main()