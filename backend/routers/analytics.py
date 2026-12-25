from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.models import Document, QueryLog, StudyArtifact, User
from backend.db.session import get_db
from backend.routers.deps import get_current_user

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/analytics")
def get_analytics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc_stats = db.execute(
        select(
            func.count(Document.id),
            func.coalesce(func.sum(Document.page_count), 0),
            func.coalesce(func.sum(Document.chunk_count), 0),
            func.coalesce(func.sum(Document.file_size_bytes), 0),
        ).where(Document.user_id == user.id)
    ).one()

    query_stats = db.execute(
        select(
            func.count(QueryLog.id),
            func.coalesce(func.avg(QueryLog.latency_ms), 0),
            func.coalesce(func.avg(QueryLog.top_similarity), 0),
        ).where(QueryLog.user_id == user.id)
    ).one()

    artifact_counts = dict(
        db.execute(
            select(StudyArtifact.artifact_type, func.count(StudyArtifact.id))
            .where(StudyArtifact.user_id == user.id)
            .group_by(StudyArtifact.artifact_type)
        ).all()
    )

    recent_queries = db.scalars(
        select(QueryLog)
        .where(QueryLog.user_id == user.id)
        .order_by(QueryLog.created_at.desc())
        .limit(10)
    ).all()

    return {
        "documents_count": int(doc_stats[0] or 0),
        "indexed_pages": int(doc_stats[1] or 0),
        "indexed_chunks": int(doc_stats[2] or 0),
        "storage_bytes": int(doc_stats[3] or 0),
        "total_queries": int(query_stats[0] or 0),
        "avg_latency_ms": round(float(query_stats[1] or 0), 1),
        "avg_similarity": round(float(query_stats[2] or 0), 3),
        "artifacts": {
            "flashcards": int(artifact_counts.get("flashcards", 0)),
            "quiz": int(artifact_counts.get("quiz", 0)),
            "mindmap": int(artifact_counts.get("mindmap", 0)),
        },
        "recent_queries": [
            {
                "id": q.id,
                "question": q.question,
                "citations_count": q.citations_count,
                "latency_ms": q.latency_ms,
                "top_similarity": round(q.top_similarity, 3),
                "created_at": q.created_at.isoformat() if q.created_at else None,
            }
            for q in recent_queries
        ],
    }
