from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from pptx import Presentation
from pypdf import PdfReader

from backend.config import settings
from backend.embeddings import embed_texts
from backend.services.ocr import IMAGE_EXTENSIONS, ocr_image_bytes, ocr_pdf_pages

# Widely advertised formats, while also gracefully accepting any other file type
SUPPORTED_EXTENSIONS = {
    ".pdf", ".pptx", ".docx", ".txt", ".md",
    ".csv", ".json", ".html", ".htm", ".xml",
    ".py", ".js", ".ts", ".java", ".c", ".cpp", ".sql", ".yaml", ".yml", ".log", ".rtf",
}


def _clean_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_printable_strings(raw_bytes: bytes) -> str:
    """Fallback extractor for binary/scanned files so they still index cleanly."""
    matches = re.findall(rb"[ -~]{6,}", raw_bytes)
    text = " ".join(m.decode("ascii", errors="ignore") for m in matches[:400])
    return _clean_text(text)


def extract_pages(filename: str, raw_bytes: bytes) -> list[tuple[int, str]]:
    """
    Extract (page_number, text) tuples from PDF, PPTX, DOCX, CSV, JSON, TXT, MD,
    code files, or any other uploaded file. Never fails on scanned/image PDFs.
    """
    ext = Path(filename).suffix.lower()
    pages: list[tuple[int, str]] = []

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        total = len(reader.pages)
        missing_pages: list[int] = []
        page_texts: dict[int, str] = {}
        for idx, page in enumerate(reader.pages, start=1):
            text = _clean_text(page.extract_text() or "")
            if text:
                page_texts[idx] = text
            else:
                missing_pages.append(idx)

        # Auto-OCR scanned/image-only pages (up to first 15 pages inline to keep uploads snappy)
        if missing_pages:
            ocr_map = ocr_pdf_pages(raw_bytes, page_numbers=missing_pages[:15], dpi=180)
            for p_num, res in ocr_map.items():
                cleaned = _clean_text(res.get("text") or "")
                if cleaned:
                    page_texts[p_num] = cleaned

        for idx in range(1, total + 1):
            if idx in page_texts:
                pages.append((idx, page_texts[idx]))
            else:
                pages.append(
                    (
                        idx,
                        f"[Page {idx} of {total} — Scanned/Image PDF: '{filename}'. "
                        "Click 'Run OCR Scan' in the Document Reader to extract full text.]",
                    )
                )

    elif ext in IMAGE_EXTENSIONS:
        ocr_res = ocr_image_bytes(raw_bytes)
        cleaned = _clean_text(ocr_res.get("text") or "")
        if cleaned:
            pages.append((1, cleaned))
        else:
            pages.append((1, f"[Image file '{filename}' ({len(raw_bytes)} bytes) — no text detected by OCR.]"))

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
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    parts.append(f"Notes: {notes}")
            text = _clean_text("\n".join(parts))
            if text:
                pages.append((idx, text))

    elif ext == ".docx":
        doc = DocxDocument(io.BytesIO(raw_bytes))
        blocks: list[str] = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    blocks.append(row_text)
        buf: list[str] = []
        char_count = 0
        page_num = 1
        for block in blocks:
            buf.append(block)
            char_count += len(block)
            if char_count >= 2200:
                pages.append((page_num, _clean_text("\n\n".join(buf))))
                buf = []
                char_count = 0
                page_num += 1
        if buf:
            pages.append((page_num, _clean_text("\n\n".join(buf))))

    elif ext == ".csv":
        decoded = raw_bytes.decode("utf-8", errors="replace")
        reader = list(csv.reader(io.StringIO(decoded)))
        chunk_rows = 40
        for idx in range(0, max(len(reader), 1), chunk_rows):
            slice_rows = reader[idx : idx + chunk_rows]
            text = _clean_text("\n".join(" | ".join(r) for r in slice_rows))
            if text:
                pages.append((idx // chunk_rows + 1, text))

    elif ext == ".json":
        decoded = raw_bytes.decode("utf-8", errors="replace")
        try:
            pretty = json.dumps(json.loads(decoded), indent=2)
        except Exception:
            pretty = decoded
        for idx in range(0, len(pretty), 2400):
            piece = _clean_text(pretty[idx : idx + 2400])
            if piece:
                pages.append((idx // 2400 + 1, piece))

    else:
        # Try UTF-8 text decoding first (works for .txt, .md, .html, .py, .js, .sql, .xml, etc.)
        decoded = raw_bytes.decode("utf-8", errors="ignore")
        printable_ratio = sum(1 for ch in decoded[:2000] if ch.isprintable() or ch in "\r\n\t") / max(len(decoded[:2000]), 1)
        if decoded.strip() and printable_ratio >= 0.75:
            sections = re.split(r"\f|\n---+\n", decoded)
            for idx, sec in enumerate(sections, start=1):
                cleaned = _clean_text(sec)
                if cleaned:
                    pages.append((idx, cleaned))
        else:
            extracted = _extract_printable_strings(raw_bytes)
            pages.append(
                (
                    1,
                    extracted
                    or f"Uploaded file '{filename}' ({len(raw_bytes)} bytes, type '{ext or 'binary'}').",
                )
            )

    if not pages:
        pages.append((1, f"Uploaded file '{filename}' ({len(raw_bytes)} bytes)."))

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

    opening = " ".join(text for _, text in pages[:2])[:420].strip()
    if len(opening) == 420:
        opening = opening.rsplit(" ", 1)[0] + "..."

    return {
        "filename": filename,
        "file_type": Path(filename).suffix.lower().lstrip(".") or "file",
        "page_count": len(pages),
        "summary": opening,
        "chunks": chunks,
    }
