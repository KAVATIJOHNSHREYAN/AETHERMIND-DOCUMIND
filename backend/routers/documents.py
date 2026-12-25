from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import BASE_DIR, settings

UPLOADS_DIR = BASE_DIR / "uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
from backend.core.security import sanitize_filename
from backend.db.models import Document, DocumentChunk, Folder, User
from backend.db.session import get_db
from backend.ingestion import SUPPORTED_EXTENSIONS, ingest_document
from backend.routers.deps import get_current_user, record_audit

router = APIRouter(prefix="/api", tags=["documents"])


class FolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    color: str = "#0f62fe"


class DocumentUpdate(BaseModel):
    folder_id: int | None = None
    tags: str | None = None
    is_favorite: bool | None = None
    is_archived: bool | None = None


def _serialize_doc(doc: Document) -> dict[str, Any]:
    return {
        "id": doc.id,
        "filename": doc.filename,
        "file_type": doc.file_type,
        "file_size_bytes": doc.file_size_bytes,
        "page_count": doc.page_count,
        "chunk_count": doc.chunk_count,
        "processing_ms": doc.processing_ms,
        "status": doc.status,
        "folder_id": doc.folder_id,
        "tags": doc.tags,
        "is_favorite": doc.is_favorite,
        "is_archived": doc.is_archived,
        "summary": doc.summary,
        "uploaded_at": doc.uploaded_at.isoformat() if doc.uploaded_at else None,
    }


@router.get("/folders")
def list_folders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    folders = db.scalars(
        select(Folder).where(Folder.user_id == user.id).order_by(Folder.created_at.desc())
    ).all()
    return {
        "folders": [
            {"id": f.id, "name": f.name, "color": f.color}
            for f in folders
        ]
    }


@router.post("/folders")
def create_folder(payload: FolderCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    folder = Folder(user_id=user.id, name=payload.name.strip(), color=payload.color)
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return {"folder": {"id": folder.id, "name": folder.name, "color": folder.color}}


@router.delete("/folders/{folder_id}")
def delete_folder(folder_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    folder = db.scalar(select(Folder).where(Folder.id == folder_id, Folder.user_id == user.id))
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found.")
    db.delete(folder)
    db.commit()
    return {"deleted": True}


@router.get("/documents")
def list_documents(
    folder_id: int | None = None,
    favorites_only: bool = False,
    include_archived: bool = False,
    q: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Document).where(Document.user_id == user.id)
    if folder_id is not None:
        stmt = stmt.where(Document.folder_id == folder_id)
    if favorites_only:
        stmt = stmt.where(Document.is_favorite.is_(True))
    if not include_archived:
        stmt = stmt.where(Document.is_archived.is_(False))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where((Document.filename.ilike(like)) | (Document.tags.ilike(like)))
    docs = db.scalars(stmt.order_by(Document.uploaded_at.desc())).all()
    return {"documents": [_serialize_doc(d) for d in docs]}


@router.post("/upload")
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    folder_id: int | None = Form(default=None),
    tags: str = Form(default=""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")

    safe_name = sanitize_filename(file.filename)
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_mb} MB limit.")

    t0 = time.perf_counter()
    try:
        ingested = ingest_document(safe_name, raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    doc = Document(
        user_id=user.id,
        folder_id=folder_id,
        filename=ingested["filename"],
        file_type=ingested["file_type"],
        file_size_bytes=len(raw_bytes),
        page_count=ingested["page_count"],
        chunk_count=len(ingested["chunks"]),
        processing_ms=elapsed_ms,
        status="indexed",
        tags=tags.strip()[:250],
        summary=ingested["summary"],
    )
    db.add(doc)
    db.flush()

    db.add_all(
        [
            DocumentChunk(
                document_id=doc.id,
                page_number=c["page_number"],
                chunk_index=c["chunk_index"],
                content=c["content"],
                embedding=c["embedding"],
            )
            for c in ingested["chunks"]
        ]
    )
    db.commit()
    db.refresh(doc)

    # Save original file locally so PDFs & images can be viewed natively in the reader
    try:
        (UPLOADS_DIR / f"{doc.id}_{doc.filename}").write_bytes(raw_bytes)
    except Exception:
        pass

    record_audit(db, user.id, "document.upload", f"Indexed {doc.filename} ({doc.chunk_count} chunks)", request)
    return {"document": _serialize_doc(doc)}


@router.patch("/documents/{document_id}")
def update_document(
    document_id: int,
    payload: DocumentUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user.id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    if payload.folder_id is not None:
        doc.folder_id = payload.folder_id if payload.folder_id > 0 else None
    if payload.tags is not None:
        doc.tags = payload.tags.strip()[:250]
    if payload.is_favorite is not None:
        doc.is_favorite = payload.is_favorite
    if payload.is_archived is not None:
        doc.is_archived = payload.is_archived

    db.commit()
    db.refresh(doc)
    return {"document": _serialize_doc(doc)}


@router.delete("/documents/{document_id}")
def delete_document(
    document_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user.id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    name = doc.filename
    db.delete(doc)
    db.commit()
    record_audit(db, user.id, "document.delete", f"Deleted {name}", request)
    return {"deleted": True, "document_id": document_id}


@router.post("/documents/{document_id}/ocr")
def run_document_ocr(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run high-precision offline OCR on an uploaded PDF or image and re-index its pgvector chunks."""
    from sqlalchemy import delete as sa_delete, func
    from backend.db.models import DocumentVersion
    from backend.embeddings import embed_texts
    from backend.ingestion import chunk_pages
    from backend.services.ocr import IMAGE_EXTENSIONS, ocr_image_bytes, ocr_pdf_pages

    doc = db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user.id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    file_path = UPLOADS_DIR / f"{doc.id}_{doc.filename}"
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Original file not found locally. Please re-upload.")

    raw_bytes = file_path.read_bytes()
    ext = Path(doc.filename).suffix.lower()

    extracted_pages: list[tuple[int, str]] = []
    confidences: list[float] = []

    if ext == ".pdf":
        ocr_map = ocr_pdf_pages(raw_bytes, dpi=200)
        for p_num, res in sorted(ocr_map.items()):
            txt = (res.get("text") or "").strip()
            if txt:
                extracted_pages.append((p_num, txt))
                if res.get("confidence"):
                    confidences.append(float(res["confidence"]))
    elif ext in IMAGE_EXTENSIONS:
        res = ocr_image_bytes(raw_bytes)
        txt = (res.get("text") or "").strip()
        if txt:
            extracted_pages.append((1, txt))
            if res.get("confidence"):
                confidences.append(float(res["confidence"]))
    else:
        raise HTTPException(status_code=400, detail="OCR is supported for PDF and image files.")

    if not extracted_pages:
        raise HTTPException(status_code=422, detail="OCR completed, but no readable text was detected.")

    chunks = chunk_pages(extracted_pages)
    vectors = embed_texts([c["content"] for c in chunks])

    db.execute(sa_delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
    db.add_all(
        [
            DocumentChunk(
                document_id=doc.id,
                page_number=c["page_number"],
                chunk_index=c["chunk_index"],
                content=c["content"],
                embedding=vec,
            )
            for c, vec in zip(chunks, vectors)
        ]
    )
    doc.page_count = max(doc.page_count, len(extracted_pages))
    doc.chunk_count = len(chunks)
    doc.summary = extracted_pages[0][1][:400]

    latest_v = db.scalar(
        select(func.coalesce(func.max(DocumentVersion.version_number), 0)).where(
            DocumentVersion.document_id == doc.id
        )
    )
    db.add(
        DocumentVersion(
            document_id=doc.id,
            version_number=int(latest_v or 0) + 1,
            change_summary=f"Offline OCR scan ({len(extracted_pages)} pages, {len(chunks)} chunks)",
            page_count=doc.page_count,
            chunk_count=doc.chunk_count,
            tags_snapshot=doc.tags,
        )
    )
    db.commit()

    avg_conf = round(sum(confidences) / len(confidences), 3) if confidences else 0.0
    return {
        "ocr_completed": True,
        "pages_scanned": len(extracted_pages),
        "chunks_indexed": len(chunks),
        "avg_confidence": avg_conf,
    }


@router.get("/documents/{document_id}/file")
def get_document_file(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Serve the original uploaded PDF/image inline for the visual reader."""
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user.id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    file_path = UPLOADS_DIR / f"{doc.id}_{doc.filename}"
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Original file not stored locally. Please re-upload.")
    return FileResponse(
        path=str(file_path),
        filename=doc.filename,
        headers={"Content-Disposition": f'inline; filename="{doc.filename}"'},
    )


@router.get("/documents/{document_id}/pages")
def get_document_pages(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return reconstructed pages for the synchronized document reader."""
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user.id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    chunks = db.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == doc.id)
        .order_by(DocumentChunk.page_number.asc(), DocumentChunk.chunk_index.asc())
    ).all()

    pages_map: dict[int, list[str]] = {}
    for c in chunks:
        pages_map.setdefault(c.page_number, []).append(c.content)

    has_file = (UPLOADS_DIR / f"{doc.id}_{doc.filename}").exists()
    return {
        "document": _serialize_doc(doc),
        "has_original_file": has_file,
        "file_url": f"/api/documents/{doc.id}/file" if has_file else None,
        "pages": [
            {"page_number": p, "content": "\n\n".join(parts)}
            for p, parts in sorted(pages_map.items())
        ],
    }
