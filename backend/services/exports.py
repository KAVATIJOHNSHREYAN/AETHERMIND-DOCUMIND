from __future__ import annotations

import csv
import io
import json
from typing import Any

from docx import Document as DocxDocument


def _build_simple_pdf(title: str, lines: list[str]) -> bytes:
    """Zero-dependency valid PDF 1.4 generator for study artifact exports."""
    def _esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("latin-1", "replace").decode("latin-1")

    content_lines = ["BT", "/F1 14 Tf", "50 760 Td", f"({_esc(title[:90])}) Tj", "/F1 10 Tf", "0 -22 Td"]
    y = 738
    for line in lines[:45]:
        if y < 60:
            break
        content_lines.append(f"({_esc(line[:95])}) Tj")
        content_lines.append("0 -15 Td")
        y -= 15
    content_lines.append("ET")
    stream = "\n".join(content_lines).encode("latin-1")

    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for obj in objs:
        offsets.append(out.tell())
        out.write(obj)
    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
    return out.getvalue()


def export_artifact(artifact_type: str, title: str, content: dict[str, Any], fmt: str) -> tuple[bytes, str, str]:
    """
    Export a study artifact (flashcards, quiz, mindmap) into
    pdf, json, markdown, csv, or docx.
    Returns: (raw_bytes, media_type, file_extension)
    """
    fmt = fmt.lower().strip()

    if fmt == "pdf":
        lines: list[str] = []
        if artifact_type == "flashcards":
            for i, c in enumerate(content.get("cards", []), start=1):
                lines.append(f"Card {i} (Page {c.get('page', 1)}): {c.get('front', '')}")
                lines.append(f"   Answer: {c.get('back', '')}")
        elif artifact_type == "quiz":
            for i, q in enumerate(content.get("questions", []), start=1):
                lines.append(f"Q{i} (Page {q.get('page', 1)}): {q.get('question', '')}")
                for idx, opt in enumerate(q.get("options", [])):
                    mark = "[x]" if idx == q.get("answer_index") else "[ ]"
                    lines.append(f"   {mark} {opt}")
        else:
            lines.extend((content.get("mermaid", "") or "").splitlines())
        return _build_simple_pdf(title, lines), "application/pdf", "pdf"

    if fmt == "json":
        data = json.dumps({"title": title, "type": artifact_type, "content": content}, indent=2).encode("utf-8")
        return data, "application/json", "json"

    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        if artifact_type == "flashcards":
            writer.writerow(["Front", "Back", "Page"])
            for c in content.get("cards", []):
                writer.writerow([c.get("front", ""), c.get("back", ""), c.get("page", "")])
        elif artifact_type == "quiz":
            writer.writerow(["Question", "Options", "Answer Index", "Explanation", "Page"])
            for q in content.get("questions", []):
                writer.writerow([
                    q.get("question", ""),
                    " | ".join(q.get("options", [])),
                    q.get("answer_index", 0),
                    q.get("explanation", ""),
                    q.get("page", ""),
                ])
        else:
            writer.writerow(["Mermaid Diagram"])
            writer.writerow([content.get("mermaid", "")])
        return buf.getvalue().encode("utf-8"), "text/csv", "csv"

    if fmt == "docx":
        doc = DocxDocument()
        doc.add_heading(title, level=1)
        if artifact_type == "flashcards":
            for i, c in enumerate(content.get("cards", []), start=1):
                doc.add_heading(f"Card {i} (Page {c.get('page', 1)})", level=2)
                doc.add_paragraph(f"Q: {c.get('front', '')}")
                doc.add_paragraph(f"A: {c.get('back', '')}")
        elif artifact_type == "quiz":
            for i, q in enumerate(content.get("questions", []), start=1):
                doc.add_heading(f"Question {i} (Page {q.get('page', 1)})", level=2)
                doc.add_paragraph(q.get("question", ""))
                for idx, opt in enumerate(q.get("options", [])):
                    marker = "*" if idx == q.get("answer_index") else "-"
                    doc.add_paragraph(f"  {marker} {opt}")
                if q.get("explanation"):
                    doc.add_paragraph(f"Explanation: {q['explanation']}")
        else:
            doc.add_paragraph(content.get("mermaid", ""))
        out = io.BytesIO()
        doc.save(out)
        return (
            out.getvalue(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "docx",
        )

    # Default: Markdown
    lines = [f"# {title}\n"]
    if artifact_type == "flashcards":
        for i, c in enumerate(content.get("cards", []), start=1):
            lines.append(f"## Card {i} (Page {c.get('page', 1)})")
            lines.append(f"**Q:** {c.get('front', '')}")
            lines.append(f"**A:** {c.get('back', '')}\n")
    elif artifact_type == "quiz":
        for i, q in enumerate(content.get("questions", []), start=1):
            lines.append(f"## Q{i}. {q.get('question', '')} *(Page {q.get('page', 1)})*")
            for idx, opt in enumerate(q.get("options", [])):
                prefix = "- [x]" if idx == q.get("answer_index") else "- [ ]"
                lines.append(f"{prefix} {opt}")
            if q.get("explanation"):
                lines.append(f"\n> {q['explanation']}\n")
    else:
        lines.append("```mermaid")
        lines.append(content.get("mermaid", ""))
        lines.append("```\n")

    return "\n".join(lines).encode("utf-8"), "text/markdown", "md"
