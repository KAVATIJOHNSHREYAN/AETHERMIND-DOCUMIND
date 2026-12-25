from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from pptx import Presentation
from pypdf import PdfReader

from backend.config import settings
from backend.embeddings import embed_texts

SUPPORTED_EXTENSIONS = {".pdf", ".pptx", ".docx", ".txt", ".md"}


def _clean_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pages(filename: str, raw_bytes: bytes) -> list[tuple[int, str]]:
    """
    Extract (page_number, text) tuples from PDF, PPTX, DOCX, TXT, or MD files.
    Page numbers are 1-indexed so citations match what the user sees.
    """
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    pages: list[tuple[int, str]] = []

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        for idx, page in enumerate(reader.pages, start=1):
            text = _clean_text(page.extract_text() or "")
            if text:
                pages.append((idx, text))

    elif ext == ".pptx":
        prs = Presentation(io.BytesIO(raw_bytes))
        for idx, slide in enumerate(prs.slides, start=1):
            parts: list[str] = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    parts.append(shape.text_frame.text)
                if shape.has_table:
                    for row in shape.table.rows:
                        parts.append(" | ".join(cell.text.strip() for cell in row.cells))
            text = _clean_text("\n".join(parts))
            if text:
                pages.append((idx, text))

    elif ext == ".docx":
        doc = DocxDocument(io.BytesIO(raw_bytes))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        # Group paragraphs into virtual pages (~2200 chars each)
        buf: list[str] = []
        char_count = 0
        page_num = 1
        for para in paragraphs:
            buf.append(para)
            char_count += len(para)
            if char_count >= 2200:
                pages.append((page_num, _clean_text("\n\n".join(buf))))
                buf = []
                char_count = 0
                page_num += 1
        if buf:
            pages.append((page_num, _clean_text("\n\n".join(buf))))

    else:  # .txt or .md
        decoded = raw_bytes.decode("utf-8", errors="replace")
        sections = re.split(r"\f|\n---+\n", decoded)
        for idx, sec in enumerate(sections, start=1):
            cleaned = _clean_text(sec)
            if cleaned:
                pages.append((idx, cleaned))

    if not pages:
        raise ValueError("No readable text could be extracted from this file.")

    return pages


def chunk_pages(
    pages: list[tuple[int, str]],
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[dict[str, Any]]:
    """Split extracted pages into overlapping chunks while preserving exact page numbers."""
    size = chunk_size or settings.chunk_size
    overlap = chunk_overlap or settings.chunk_overlap

    chunks: list[dict[str, Any]] = []
    chunk_index = 0

    for page_num, text in pages:
        if len(text) <= size:
            chunks.append(
                {
                    "page_number": page_num,
                    "chunk_index": chunk_index,
                    "content": text,
                }
            )
            chunk_index += 1
            continue

        start = 0
        while start < len(text):
            end = min(start + size, len(text))
            # Prefer breaking on a sentence or newline boundary
            if end < len(text):
                boundary = max(
                    text.rfind(". ", start + size // 2, end),
                    text.rfind("\n", start + size // 2, end),
                )
                if boundary != -1:
                    end = boundary + 1

            piece = text[start:end].strip()
            if piece:
                chunks.append(
                    {
                        "page_number": page_num,
                        "chunk_index": chunk_index,
                        "content": piece,
                    }
                )
                chunk_index += 1

            if end >= len(text):
                break
            start = max(end - overlap, start + 1)

    return chunks


def ingest_document(filename: str, raw_bytes: bytes) -> dict[str, Any]:
    """Full pipeline: extract pages -> chunk -> embed -> return structured payload."""
    pages = extract_pages(filename, raw_bytes)
    chunks = chunk_pages(pages)
    embeddings = embed_texts([c["content"] for c in chunks])

    for chunk, vec in zip(chunks, embeddings):
        chunk["embedding"] = vec

    # Build a concise preview summary from the opening content
    opening = " ".join(text for _, text in pages[:2])[:420].strip()
    if len(opening) == 420:
        opening = opening.rsplit(" ", 1)[0] + "..."

    return {
        "filename": filename,
        "file_type": Path(filename).suffix.lower().lstrip("."),
        "page_count": len(pages),
        "summary": opening,
        "chunks": chunks,
    }
