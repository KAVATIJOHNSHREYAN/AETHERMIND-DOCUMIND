from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import Document, DocumentChunk, QueryLog, User
from backend.db.session import get_db
from backend.embeddings import embed_query
from backend.llm import answer_question
from backend.routers.deps import get_current_user

router = APIRouter(prefix="/api", tags=["rag"])


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    document_id: int | None = None
    folder_id: int | None = None
    top_k: int = Field(default=5, ge=1, le=15)


class SemanticSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000)
    document_id: int | None = None
    folder_id: int | None = None
    file_type: str | None = None
    min_score: float = Field(default=0.0, ge=0.0, le=1.0)
    top_k: int = Field(default=8, ge=1, le=25)


def _vector_search(
    db: Session,
    user_id: int,
    query_vec: list[float],
    document_id: int | None = None,
    folder_id: int | None = None,
    file_type: str | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    distance = DocumentChunk.embedding.cosine_distance(query_vec)
    stmt = (
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            Document.filename,
            Document.file_type,
            DocumentChunk.page_number,
            DocumentChunk.chunk_index,
            DocumentChunk.content,
            (1.0 - distance).label("similarity"),
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(Document.user_id == user_id, Document.is_archived.is_(False))
    )
    if document_id is not None:
        stmt = stmt.where(Document.id == document_id)
    if folder_id is not None:
        stmt = stmt.where(Document.folder_id == folder_id)
    if file_type:
        stmt = stmt.where(Document.file_type == file_type.lower().lstrip("."))

    rows = db.execute(stmt.order_by(distance.asc()).limit(top_k)).all()
    return [
        {
            "id": r.id,
            "document_id": r.document_id,
            "filename": r.filename,
            "file_type": r.file_type,
            "page_number": r.page_number,
            "chunk_index": r.chunk_index,
            "content": r.content,
            "similarity": float(r.similarity or 0.0),
        }
        for r in rows
    ]


@router.post("/ask")
async def ask_rag(
    payload: AskRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    q_vec = embed_query(payload.question)
    chunks = _vector_search(
        db=db,
        user_id=user.id,
        query_vec=q_vec,
        document_id=payload.document_id,
        folder_id=payload.folder_id,
        top_k=payload.top_k,
    )
    result = await answer_question(payload.question, chunks)
    latency_ms = int((time.perf_counter() - t0) * 1000)

    db.add(
        QueryLog(
            user_id=user.id,
            document_id=payload.document_id,
            question=payload.question,
            answer_preview=(result.get("answer") or "")[:300],
            citations_count=len(result.get("citations") or []),
            top_similarity=chunks[0]["similarity"] if chunks else 0.0,
            latency_ms=latency_ms,
            engine=result.get("engine", "offline-extractive-engine"),
        )
    )
    db.commit()

    result["latency_ms"] = latency_ms
    return result


@router.post("/search")
def semantic_search(
    payload: SemanticSearchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    q_vec = embed_query(payload.query)
    hits = _vector_search(
        db=db,
        user_id=user.id,
        query_vec=q_vec,
        document_id=payload.document_id,
        folder_id=payload.folder_id,
        file_type=payload.file_type,
        top_k=payload.top_k,
    )
    filtered = [h for h in hits if h["similarity"] >= payload.min_score]
    return {
        "query": payload.query,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "results": [
            {
                "document_id": h["document_id"],
                "filename": h["filename"],
                "file_type": h["file_type"],
                "page_number": h["page_number"],
                "chunk_index": h["chunk_index"],
                "similarity": round(h["similarity"], 3),
                "excerpt": h["content"][:420] + ("..." if len(h["content"]) > 420 else ""),
            }
            for h in filtered
        ],
    }
