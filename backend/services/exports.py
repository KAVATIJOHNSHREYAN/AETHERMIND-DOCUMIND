from __future__ import annotations

import csv
import io
import json
from typing import Any

from docx import Document as DocxDocument


def export_artifact(artifact_type: str, title: str, content: dict[str, Any], fmt: str) -> tuple[bytes, str, str]:
    """
    Export a study artifact (flashcards, quiz, mindmap) into
    json, markdown, csv, or docx.
    Returns: (raw_bytes, media_type, file_extension)
    """
    fmt = fmt.lower().strip()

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
