from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import User, UserSettings
from backend.db.session import get_db
from backend.routers.deps import get_current_user

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsUpdate(BaseModel):
    embedding_model: str | None = None
    retrieval_depth: int | None = Field(default=None, ge=1, le=15)
    chunk_size: int | None = Field(default=None, ge=200, le=3000)
    chunk_overlap: int | None = Field(default=None, ge=0, le=600)
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    citation_format: str | None = None
    response_length: str | None = None
    export_format: str | None = None


def _get_or_create_settings(db: Session, user_id: int) -> UserSettings:
    st = db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if not st:
        st = UserSettings(user_id=user_id)
        db.add(st)
        db.commit()
        db.refresh(st)
    return st


@router.get("")
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    st = _get_or_create_settings(db, user.id)
    return {
        "settings": {
            "embedding_model": st.embedding_model,
            "retrieval_depth": st.retrieval_depth,
            "chunk_size": st.chunk_size,
            "chunk_overlap": st.chunk_overlap,
            "similarity_threshold": st.similarity_threshold,
            "citation_format": st.citation_format,
            "response_length": st.response_length,
            "export_format": st.export_format,
        }
    }


@router.put("")
def update_settings(
    payload: SettingsUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    st = _get_or_create_settings(db, user.id)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(st, field, value)
    db.commit()
    db.refresh(st)
    return {"updated": True}
