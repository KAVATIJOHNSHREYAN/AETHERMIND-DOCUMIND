from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from backend import database as db
from backend.config import BASE_DIR, settings
from backend.embeddings import embed_query, embedding_backend_name
from backend.ingestion import SUPPORTED_EXTENSIONS, ingest_document
from backend.llm import (
    answer_question,
    generate_flashcards,
    generate_mindmap,
    generate_quiz,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield
    db.close_pool()


app = FastAPI(
    title="DocuMind — Private Offline RAG Knowledge Base & Study Assistant",
    version="1.0.0",
    lifespan=lifespan,
)

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


# --- Request Schemas ---
class AskRequest(BaseModel):
    question: str = Field(..., min_length=2)
    document_id: int | None = None
    top_k: int = Field(default=5, ge=1, le=12)


class StudyRequest(BaseModel):
    document_id: int
    count: int = Field(default=6, ge=2, le=15)


# --- Full-Stack Web UI ---
@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    docs = db.list_documents()
    total_pages = sum(int(d.get("page_count") or 0) for d in docs)
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "documents": docs,
            "total_pages": total_pages,
            "supported_formats": ", ".join(sorted(SUPPORTED_EXTENSIONS)),
        },
    )


# --- API Endpoints ---
@app.get("/api/health")
async def health() -> dict[str, Any]:
    docs = db.list_documents()
    return {
        "status": "ok",
        "database": "neon-postgresql-pgvector",
        "embedding_backend": embedding_backend_name(),
        "document_count": len(docs),
    }


@app.get("/api/documents")
async def api_list_documents() -> dict[str, Any]:
    return {"documents": db.list_documents()}


@app.post("/api/upload")
async def api_upload_document(file: UploadFile = File(...)) -> dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")

    ext = Path(file.filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        ingested = ingest_document(file.filename, raw_bytes)
        doc = db.insert_document(
            filename=ingested["filename"],
            file_type=ingested["file_type"],
            page_count=ingested["page_count"],
            summary=ingested["summary"],
            chunks=ingested["chunks"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to ingest document")
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc

    return {"document": doc}


@app.delete("/api/documents/{document_id}")
async def api_delete_document(document_id: int) -> dict[str, Any]:
    deleted = db.delete_document(document_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"deleted": True, "document_id": document_id}


@app.post("/api/ask")
async def api_ask(payload: AskRequest) -> dict[str, Any]:
    q_vec = embed_query(payload.question)
    chunks = db.search_similar_chunks(
        query_embedding=q_vec,
        document_id=payload.document_id,
        top_k=payload.top_k,
    )
    return await answer_question(payload.question, chunks)


@app.post("/api/study/flashcards")
async def api_flashcards(payload: StudyRequest) -> dict[str, Any]:
    doc = db.get_document(payload.document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    chunks = db.get_document_chunks(payload.document_id)
    result = await generate_flashcards(doc["filename"], chunks, count=payload.count)
    db.save_study_artifact(
        document_id=payload.document_id,
        artifact_type="flashcards",
        title=f"Flashcards — {doc['filename']}",
        content_json=result,
    )
    return result


@app.post("/api/study/quiz")
async def api_quiz(payload: StudyRequest) -> dict[str, Any]:
    doc = db.get_document(payload.document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    chunks = db.get_document_chunks(payload.document_id)
    result = await generate_quiz(doc["filename"], chunks, count=payload.count)
    db.save_study_artifact(
        document_id=payload.document_id,
        artifact_type="quiz",
        title=f"Quiz — {doc['filename']}",
        content_json=result,
    )
    return result


@app.post("/api/study/mindmap")
async def api_mindmap(payload: StudyRequest) -> dict[str, Any]:
    doc = db.get_document(payload.document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    chunks = db.get_document_chunks(payload.document_id)
    result = await generate_mindmap(doc["filename"], chunks)
    db.save_study_artifact(
        document_id=payload.document_id,
        artifact_type="mindmap",
        title=f"Mind-Map — {doc['filename']}",
        content_json=result,
    )
    return result


@app.get("/api/study/artifacts")
async def api_list_artifacts(document_id: int | None = None) -> dict[str, Any]:
    return {"artifacts": db.list_study_artifacts(document_id)}
