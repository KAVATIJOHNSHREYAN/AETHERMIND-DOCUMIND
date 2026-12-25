from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import BASE_DIR
from backend.core.security import check_rate_limit
from backend.db.models import Document, Folder, User
from backend.db.session import get_db, init_database
from backend.embeddings import embedding_backend_name
from backend.ingestion import SUPPORTED_EXTENSIONS
from backend.routers import advanced, analytics, auth, documents, rag, settings as settings_router, study, workspace
from backend.routers.deps import get_current_user

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_database()
    yield


app = FastAPI(
    title="DocuMind — Private Offline RAG Knowledge Base & Study Assistant",
    version="2.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def security_headers_and_rate_limit(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        check_rate_limit(request)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# Mount modular routers
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(rag.router)
app.include_router(study.router)
app.include_router(analytics.router)
app.include_router(settings_router.router)
app.include_router(workspace.router)
app.include_router(advanced.router)

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.get("/", response_class=HTMLResponse)
def index(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = db.scalars(
        select(Document)
        .where(Document.user_id == user.id, Document.is_archived.is_(False))
        .order_by(Document.uploaded_at.desc())
    ).all()
    folders = db.scalars(
        select(Folder).where(Folder.user_id == user.id).order_by(Folder.created_at.desc())
    ).all()
    total_pages = sum(int(d.page_count or 0) for d in docs)
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "user": user,
            "documents": docs,
            "folders": folders,
            "total_pages": total_pages,
            "supported_formats": ", ".join(sorted(SUPPORTED_EXTENSIONS)),
        },
    )


@app.get("/api/health")
def health(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    docs = db.scalars(select(Document.id).where(Document.user_id == user.id)).all()
    return {
        "status": "ok",
        "database": "neon-postgresql-pgvector-sqlalchemy",
        "embedding_backend": embedding_backend_name(),
        "document_count": len(docs),
    }
