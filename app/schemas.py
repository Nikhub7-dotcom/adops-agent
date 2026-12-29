"""Core data models shared across ingestion, retrieval and the agent.

API request/response models and the structured answer model are added in the
steps where they are first used.
"""
import uuid
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field

DocType = Literal["pdf", "html", "txt"]


class DocumentMetadata(BaseModel):
    doc_name: str = Field(min_length=1)
    doc_type: DocType
    source_url: Optional[str] = None
    section: Optional[str] = None
    page: Optional[int] = Field(default=None, ge=1)


class Chunk(BaseModel):
    chunk_id: str
    text: str = Field(min_length=1)
    metadata: DocumentMetadata

    @classmethod
    def create(cls, text: str, metadata: DocumentMetadata) -> "Chunk":
        """Build a chunk with a deterministic ID so re-ingestion never duplicates."""
        normalized = " ".join(text.split())
        key = f"{metadata.doc_name}|{metadata.page}|{metadata.section}|{normalized}"
        chunk_id = str(uuid.uuid5(uuid.NAMESPACE_URL, key))
        return cls(chunk_id=chunk_id, text=text, metadata=metadata)


class RetrievedChunk(BaseModel):
    """A chunk plus every score/rank it collected on its way through retrieval.

    Keeping all of them makes retrieval inspectable and lets the evaluation
    compare dense vs BM25 vs hybrid vs reranked.
    """

    chunk: Chunk
    dense_score: Optional[float] = None
    dense_rank: Optional[int] = None
    bm25_score: Optional[float] = None
    bm25_rank: Optional[int] = None
    rrf_score: Optional[float] = None
    rerank_score: Optional[float] = None


class QueryCategory(str, Enum):
    VAST_ERROR = "vast_error"
    AD_DELIVERY = "ad_delivery"
    PUBLISHER_INTEGRATION = "publisher_integration"
    GENERAL_ADTECH = "general_adtech"
    OFF_TOPIC = "off_topic"
    UNCLEAR = "unclear"

class SourceEntry(BaseModel):
    """One row of data/manifest.json."""

    file_name: str
    title: str
    url: str
    doc_type: DocType
    publisher: str
    license_note: str
    download_url: Optional[str] = None
    manual: bool = False


class DocumentSection(BaseModel):
    """Text under a single heading (and page) of one document.

    Output of the loaders, input of the chunker.
    """

    text: str = Field(min_length=1)
    metadata: DocumentMetadata