from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import AuditLog, Bookmark, Document, Note, QueryLog, StudyArtifact, User
from backend.db.session import get_db
from backend.routers.deps import get_current_user

router = APIRouter(prefix="/api", tags=["workspace"])


class NoteCreate(BaseModel):
    document_id: int
    page_number: int = Field(default=1, ge=1)
    content: str = Field(..., min_length=1, max_length=4000)


class BookmarkCreate(BaseModel):
    document_id: int
    page_number: int = Field(default=1, ge=1)
    label: str = Field(default="", max_length=200)


@router.get("/notes")
def list_notes(document_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Note).where(Note.user_id == user.id)
    if document_id is not None:
        stmt = stmt.where(Note.document_id == document_id)
    notes = db.scalars(stmt.order_by(Note.created_at.desc()).limit(100)).all()
    return {
        "notes": [
            {
                "id": n.id,
                "document_id": n.document_id,
                "page_number": n.page_number,
                "content": n.content,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notes
        ]
    }


@router.post("/notes")
def create_note(payload: NoteCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = db.scalar(select(Document).where(Document.id == payload.document_id, Document.user_id == user.id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    note = Note(
        user_id=user.id,
        document_id=doc.id,
        page_number=payload.page_number,
        content=payload.content.strip(),
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return {
        "note": {
            "id": note.id,
            "document_id": note.document_id,
            "page_number": note.page_number,
            "content": note.content,
        }
    }


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    note = db.scalar(select(Note).where(Note.id == note_id, Note.user_id == user.id))
    if not note:
        raise HTTPException(status_code=404, detail="Note not found.")
    db.delete(note)
    db.commit()
    return {"deleted": True}


@router.get("/bookmarks")
def list_bookmarks(document_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Bookmark).where(Bookmark.user_id == user.id)
    if document_id is not None:
        stmt = stmt.where(Bookmark.document_id == document_id)
    bms = db.scalars(stmt.order_by(Bookmark.created_at.desc()).limit(100)).all()
    return {
        "bookmarks": [
            {
                "id": b.id,
                "document_id": b.document_id,
                "page_number": b.page_number,
                "label": b.label or f"Page {b.page_number}",
                "created_at": b.created_at.isoformat() if b.created_at else None,
            }
            for b in bms
        ]
    }


@router.post("/bookmarks")
def create_bookmark(payload: BookmarkCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = db.scalar(select(Document).where(Document.id == payload.document_id, Document.user_id == user.id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    bm = Bookmark(
        user_id=user.id,
        document_id=doc.id,
        page_number=payload.page_number,
        label=payload.label.strip() or f"{doc.filename} — Page {payload.page_number}",
    )
    db.add(bm)
    db.commit()
    db.refresh(bm)
    return {"bookmark": {"id": bm.id, "document_id": bm.document_id, "page_number": bm.page_number, "label": bm.label}}


@router.delete("/bookmarks/{bookmark_id}")
def delete_bookmark(bookmark_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    bm = db.scalar(select(Bookmark).where(Bookmark.id == bookmark_id, Bookmark.user_id == user.id))
    if not bm:
        raise HTTPException(status_code=404, detail="Bookmark not found.")
    db.delete(bm)
    db.commit()
    return {"deleted": True}


@router.get("/history")
def get_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    queries = db.scalars(
        select(QueryLog).where(QueryLog.user_id == user.id).order_by(QueryLog.created_at.desc()).limit(25)
    ).all()
    artifacts = db.scalars(
        select(StudyArtifact).where(StudyArtifact.user_id == user.id).order_by(StudyArtifact.created_at.desc()).limit(25)
    ).all()
    audits = db.scalars(
        select(AuditLog).where(AuditLog.user_id == user.id).order_by(AuditLog.created_at.desc()).limit(25)
    ).all()
    return {
        "queries": [
            {
                "id": q.id,
                "question": q.question,
                "answer_preview": q.answer_preview,
                "citations_count": q.citations_count,
                "latency_ms": q.latency_ms,
                "created_at": q.created_at.isoformat() if q.created_at else None,
            }
            for q in queries
        ],
        "artifacts": [
            {
                "id": a.id,
                "document_id": a.document_id,
                "artifact_type": a.artifact_type,
                "title": a.title,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in artifacts
        ],
        "activity": [
            {
                "id": ev.id,
                "action": ev.action,
                "detail": ev.detail,
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
            for ev in audits
        ],
    }
