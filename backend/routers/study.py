from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import Document, DocumentChunk, StudyArtifact, User
from backend.db.session import get_db
from backend.llm import generate_flashcards, generate_mindmap, generate_quiz
from backend.routers.deps import get_current_user
from backend.services.exports import export_artifact

router = APIRouter(prefix="/api/study", tags=["study"])


class StudyRequest(BaseModel):
    document_id: int
    count: int = Field(default=6, ge=2, le=15)


class ArtifactUpdate(BaseModel):
    title: str | None = None
    content_json: dict[str, Any] | None = None


def _get_doc_and_chunks(db: Session, user_id: int, document_id: int) -> tuple[Document, list[dict[str, Any]]]:
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user_id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    rows = db.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == doc.id)
        .order_by(DocumentChunk.page_number.asc(), DocumentChunk.chunk_index.asc())
        .limit(80)
    ).all()
    chunks = [
        {"id": r.id, "page_number": r.page_number, "chunk_index": r.chunk_index, "content": r.content}
        for r in rows
    ]
    return doc, chunks


@router.post("/flashcards")
async def create_flashcards(
    payload: StudyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc, chunks = _get_doc_and_chunks(db, user.id, payload.document_id)
    result = await generate_flashcards(doc.filename, chunks, count=payload.count)
    art = StudyArtifact(
        user_id=user.id,
        document_id=doc.id,
        artifact_type="flashcards",
        title=f"Flashcards — {doc.filename}",
        content_json=result,
    )
    db.add(art)
    db.commit()
    db.refresh(art)
    return {**result, "artifact_id": art.id}


@router.post("/quiz")
async def create_quiz(
    payload: StudyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc, chunks = _get_doc_and_chunks(db, user.id, payload.document_id)
    result = await generate_quiz(doc.filename, chunks, count=payload.count)
    art = StudyArtifact(
        user_id=user.id,
        document_id=doc.id,
        artifact_type="quiz",
        title=f"Quiz — {doc.filename}",
        content_json=result,
    )
    db.add(art)
    db.commit()
    db.refresh(art)
    return {**result, "artifact_id": art.id}


@router.post("/mindmap")
async def create_mindmap(
    payload: StudyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc, chunks = _get_doc_and_chunks(db, user.id, payload.document_id)
    result = await generate_mindmap(doc.filename, chunks)
    art = StudyArtifact(
        user_id=user.id,
        document_id=doc.id,
        artifact_type="mindmap",
        title=f"Mind-Map — {doc.filename}",
        content_json=result,
    )
    db.add(art)
    db.commit()
    db.refresh(art)
    return {**result, "artifact_id": art.id}


@router.get("/artifacts")
def list_artifacts(
    document_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(StudyArtifact).where(StudyArtifact.user_id == user.id)
    if document_id is not None:
        stmt = stmt.where(StudyArtifact.document_id == document_id)
    items = db.scalars(stmt.order_by(StudyArtifact.created_at.desc()).limit(40)).all()
    return {
        "artifacts": [
            {
                "id": a.id,
                "document_id": a.document_id,
                "artifact_type": a.artifact_type,
                "title": a.title,
                "content_json": a.content_json,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in items
        ]
    }


@router.patch("/artifacts/{artifact_id}")
def update_artifact(
    artifact_id: int,
    payload: ArtifactUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    art = db.scalar(
        select(StudyArtifact).where(StudyArtifact.id == artifact_id, StudyArtifact.user_id == user.id)
    )
    if not art:
        raise HTTPException(status_code=404, detail="Artifact not found.")
    if payload.title is not None:
        art.title = payload.title.strip()[:250]
    if payload.content_json is not None:
        art.content_json = payload.content_json
    db.commit()
    return {"updated": True, "id": art.id}


@router.get("/artifacts/{artifact_id}/export")
def download_artifact(
    artifact_id: int,
    fmt: str = "markdown",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    art = db.scalar(
        select(StudyArtifact).where(StudyArtifact.id == artifact_id, StudyArtifact.user_id == user.id)
    )
    if not art:
        raise HTTPException(status_code=404, detail="Artifact not found.")

    raw_bytes, media_type, ext = export_artifact(art.artifact_type, art.title, art.content_json, fmt)
    safe_slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in art.title)[:60]
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{safe_slug}.{ext}"'},
    )
