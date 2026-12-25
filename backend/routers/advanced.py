from __future__ import annotations

import platform
import re
from collections import Counter
from typing import Any

import httpx
import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.models import (
    Document,
    DocumentChunk,
    DocumentVersion,
    KnowledgeEdge,
    KnowledgeNode,
    LearningPath,
    QueryLog,
    SemanticWorkspace,
    StudyArtifact,
    TutorSession,
    User,
)
from backend.db.session import get_db
from backend.embeddings import embed_query, embedding_backend_name
from backend.llm import STOPWORDS, _extract_keywords, _sanitize_mermaid_label
from backend.routers.deps import get_current_user

router = APIRouter(prefix="/api/advanced", tags=["advanced-ai"])


# --- 1. Knowledge Graph ---
@router.post("/knowledge-graph/build")
def build_knowledge_graph(
    document_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc_stmt = select(Document).where(Document.user_id == user.id, Document.is_archived.is_(False))
    if document_id is not None:
        doc_stmt = doc_stmt.where(Document.id == document_id)
    docs = db.scalars(doc_stmt).all()

    db.execute(delete(KnowledgeNode).where(KnowledgeNode.user_id == user.id))
    db.execute(delete(KnowledgeEdge).where(KnowledgeEdge.user_id == user.id))

    edge_weights: Counter[tuple[str, str]] = Counter()
    seen_nodes: set[tuple[int, str]] = set()
    nodes_out: list[dict[str, Any]] = []

    for doc in docs:
        chunks = db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == doc.id)
            .order_by(DocumentChunk.page_number.asc())
            .limit(30)
        ).all()
        for c in chunks:
            kws = _extract_keywords(c.content, limit=4)
            labels = [k.title() for k in kws]
            for lbl in labels:
                if (doc.id, lbl) not in seen_nodes and len(seen_nodes) < 40:
                    seen_nodes.add((doc.id, lbl))
                    node = KnowledgeNode(
                        user_id=user.id,
                        document_id=doc.id,
                        label=lbl,
                        node_type="concept",
                        page_number=c.page_number,
                        excerpt=c.content[:260],
                    )
                    db.add(node)
                    nodes_out.append(
                        {
                            "label": lbl,
                            "document_id": doc.id,
                            "filename": doc.filename,
                            "page_number": c.page_number,
                            "excerpt": c.content[:260],
                        }
                    )
            for i in range(len(labels)):
                for j in range(i + 1, len(labels)):
                    a, b = sorted((labels[i], labels[j]))
                    edge_weights[(a, b)] += 1

    edges_out: list[dict[str, Any]] = []
    for (src, dst), w in edge_weights.most_common(35):
        db.add(KnowledgeEdge(user_id=user.id, source_label=src, target_label=dst, relation="related_to", weight=w))
        edges_out.append({"source": src, "target": dst, "weight": w})

    db.commit()

    # Build Mermaid graph for instant interactive rendering
    mermaid_lines = ["graph LR"]
    for idx, e in enumerate(edges_out[:22]):
        s_id = f"N{abs(hash(e['source'])) % 10000}"
        t_id = f"N{abs(hash(e['target'])) % 10000}"
        mermaid_lines.append(
            f'  {s_id}["{_sanitize_mermaid_label(e["source"], 26)}"] --- {t_id}["{_sanitize_mermaid_label(e["target"], 26)}"]'
        )
    if len(mermaid_lines) == 1:
        mermaid_lines.append('  Empty["Upload documents to build Knowledge Graph"]')

    return {"nodes": nodes_out, "edges": edges_out, "mermaid": "\n".join(mermaid_lines)}


@router.get("/knowledge-graph")
def get_knowledge_graph(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    nodes = db.scalars(select(KnowledgeNode).where(KnowledgeNode.user_id == user.id).limit(50)).all()
    edges = db.scalars(select(KnowledgeEdge).where(KnowledgeEdge.user_id == user.id).limit(50)).all()
    mermaid_lines = ["graph LR"]
    for e in edges[:22]:
        s_id = f"N{abs(hash(e.source_label)) % 10000}"
        t_id = f"N{abs(hash(e.target_label)) % 10000}"
        mermaid_lines.append(
            f'  {s_id}["{_sanitize_mermaid_label(e.source_label, 26)}"] --- {t_id}["{_sanitize_mermaid_label(e.target_label, 26)}"]'
        )
    return {
        "nodes": [
            {
                "id": n.id,
                "label": n.label,
                "document_id": n.document_id,
                "page_number": n.page_number,
                "excerpt": n.excerpt,
            }
            for n in nodes
        ],
        "edges": [{"source": e.source_label, "target": e.target_label, "weight": e.weight} for e in edges],
        "mermaid": "\n".join(mermaid_lines) if len(mermaid_lines) > 1 else 'graph LR\n  Empty["Click Rebuild Graph"]',
    }


# --- 2. AI Tutor Mode ---
class TutorStepRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=300)
    user_answer: str | None = None
    document_id: int | None = None
    difficulty: str = "intermediate"


@router.post("/tutor/step")
def tutor_step(payload: TutorStepRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q_vec = embed_query(payload.topic)
    dist = DocumentChunk.embedding.cosine_distance(q_vec)
    stmt = (
        select(DocumentChunk, Document.filename)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(Document.user_id == user.id)
    )
    if payload.document_id is not None:
        stmt = stmt.where(Document.id == payload.document_id)
    hits = db.execute(stmt.order_by(dist.asc()).limit(3)).all()

    if not hits:
        return {
            "explanation": "Upload a document first so the AI Tutor can teach you directly from your study material.",
            "hint": "Use the Upload Knowledge Source card on the left.",
            "question": "Which topic would you like to upload first?",
            "mastery_score": 0,
            "citations": [],
        }

    top_chunk, top_file = hits[0]
    kws = _extract_keywords(top_chunk.content, limit=4)
    key_term = kws[0].title() if kws else payload.topic

    feedback = ""
    mastery = 60
    if payload.user_answer:
        ans_words = set(re.findall(r"[a-z0-9]+", payload.user_answer.lower()))
        ref_words = set(re.findall(r"[a-z0-9]+", top_chunk.content.lower())) - STOPWORDS
        overlap = len(ans_words & ref_words)
        if overlap >= 3:
            feedback = f"Great work! Your answer aligns well with [{top_file} | Page {top_chunk.page_number}]."
            mastery = 85
        else:
            feedback = f"Close! Try connecting your answer to '{key_term}' from [{top_file} | Page {top_chunk.page_number}]."
            mastery = 55

    session = TutorSession(
        user_id=user.id,
        document_id=payload.document_id or top_chunk.document_id,
        topic=payload.topic,
        difficulty=payload.difficulty,
        mastery_score=mastery,
        history_json=[{"topic": payload.topic, "answer": payload.user_answer, "mastery": mastery}],
    )
    db.add(session)
    db.commit()

    return {
        "session_id": session.id,
        "feedback": feedback,
        "explanation": f"Step-by-step concept from {top_file} [Page {top_chunk.page_number}]:\n\n{top_chunk.content[:420]}",
        "hint": f"Focus on the role of '{key_term}' on Page {top_chunk.page_number}.",
        "question": f"In your own words, how does '{key_term}' work according to Page {top_chunk.page_number}?",
        "mastery_score": mastery,
        "citations": [
            {"document_id": c.document_id, "filename": fn, "page_number": c.page_number, "excerpt": c.content[:220]}
            for c, fn in hits
        ],
    }


# --- 3. Document Timeline ---
@router.get("/timeline/{document_id}")
def get_document_timeline(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user.id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    versions = db.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc.id)
        .order_by(DocumentVersion.version_number.desc())
    ).all()
    if not versions:
        v = DocumentVersion(
            document_id=doc.id,
            version_number=1,
            change_summary="Initial indexed version",
            page_count=doc.page_count,
            chunk_count=doc.chunk_count,
            tags_snapshot=doc.tags,
        )
        db.add(v)
        db.commit()
        versions = [v]
    return {
        "document": doc.filename,
        "versions": [
            {
                "id": v.id,
                "version_number": v.version_number,
                "change_summary": v.change_summary,
                "page_count": v.page_count,
                "chunk_count": v.chunk_count,
                "created_at": v.created_at.isoformat() if v.created_at else None,
            }
            for v in versions
        ],
    }


@router.post("/timeline/{document_id}/snapshot")
def create_timeline_snapshot(
    document_id: int,
    summary: str = "Manual version snapshot",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user.id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    latest = db.scalar(
        select(func.coalesce(func.max(DocumentVersion.version_number), 0)).where(
            DocumentVersion.document_id == doc.id
        )
    )
    v = DocumentVersion(
        document_id=doc.id,
        version_number=int(latest or 0) + 1,
        change_summary=summary[:240],
        page_count=doc.page_count,
        chunk_count=doc.chunk_count,
        tags_snapshot=doc.tags,
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return {"version_number": v.version_number, "id": v.id}


# --- 5. Study Command Center ---
@router.get("/command-center")
def study_command_center(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    docs_count = db.scalar(select(func.count(Document.id)).where(Document.user_id == user.id)) or 0
    queries_count = db.scalar(select(func.count(QueryLog.id)).where(QueryLog.user_id == user.id)) or 0
    artifacts_count = db.scalar(select(func.count(StudyArtifact.id)).where(StudyArtifact.user_id == user.id)) or 0
    avg_mastery = db.scalar(
        select(func.coalesce(func.avg(TutorSession.mastery_score), 72)).where(TutorSession.user_id == user.id)
    )
    return {
        "documents": int(docs_count),
        "queries": int(queries_count),
        "artifacts": int(artifacts_count),
        "mastery_score": round(float(avg_mastery or 72), 1),
        "study_streak_days": max(1, min(30, int(queries_count) + int(artifacts_count))),
        "estimated_study_hours": round((int(queries_count) * 0.15) + (int(artifacts_count) * 0.4), 1),
        "recommendations": [
            "Generate Flashcards for your most recently uploaded document.",
            "Run a 5-question Quiz Mode session to boost mastery above 85%.",
            "Explore the Knowledge Graph to connect cross-document concepts.",
        ],
    }


# --- 6. Semantic Workspaces (Auto-Clustering) ---
@router.post("/workspaces/cluster")
def cluster_semantic_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    docs = db.scalars(select(Document).where(Document.user_id == user.id, Document.is_archived.is_(False))).all()
    db.execute(delete(SemanticWorkspace).where(SemanticWorkspace.user_id == user.id))

    if not docs:
        db.commit()
        return {"workspaces": []}

    # Group by mean embedding similarity (greedy cosine clustering)
    doc_vecs: list[tuple[Document, np.ndarray]] = []
    for d in docs:
        chunks = db.scalars(select(DocumentChunk.embedding).where(DocumentChunk.document_id == d.id).limit(10)).all()
        if chunks:
            arr = np.mean([np.array(v, dtype=np.float32) for v in chunks], axis=0)
            norm = np.linalg.norm(arr)
            if norm > 0:
                arr /= norm
            doc_vecs.append((d, arr))

    clusters: list[list[tuple[Document, np.ndarray]]] = []
    for item in doc_vecs:
        placed = False
        for cl in clusters:
            sim = float(np.dot(item[1], cl[0][1]))
            if sim >= 0.35:
                cl.append(item)
                placed = True
                break
        if not placed:
            clusters.append([item])

    out = []
    for idx, cl in enumerate(clusters, start=1):
        combined_text = " ".join((d.summary or d.filename) for d, _ in cl)
        kws = _extract_keywords(combined_text, limit=3)
        name = f"Cluster {idx}: {', '.join(k.title() for k in kws[:2])}" if kws else f"Workspace {idx}"
        ws = SemanticWorkspace(
            user_id=user.id,
            name=name,
            keywords=", ".join(kws),
            document_ids_json=[d.id for d, _ in cl],
        )
        db.add(ws)
        out.append({"name": name, "keywords": ws.keywords, "document_ids": ws.document_ids_json})

    db.commit()
    return {"workspaces": out}


# --- 7. AI Research Assistant (Multi-Document Comparison) ---
class ResearchCompareRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1500)
    document_ids: list[int] = Field(default_factory=list)


@router.post("/research/compare")
def research_compare(
    payload: ResearchCompareRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q_vec = embed_query(payload.question)
    dist = DocumentChunk.embedding.cosine_distance(q_vec)
    stmt = (
        select(DocumentChunk, Document.filename)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(Document.user_id == user.id)
    )
    if payload.document_ids:
        stmt = stmt.where(Document.id.in_(payload.document_ids))
    rows = db.execute(stmt.order_by(dist.asc()).limit(8)).all()

    by_doc: dict[str, list[dict[str, Any]]] = {}
    for c, fn in rows:
        by_doc.setdefault(fn, []).append(
            {"document_id": c.document_id, "page_number": c.page_number, "excerpt": c.content[:280]}
        )

    lines = [f"Cross-Document Research Synthesis for: '{payload.question}'\n"]
    for fn, items in by_doc.items():
        top = items[0]
        lines.append(f"- **{fn} [Page {top['page_number']}]**: {top['excerpt']}")

    return {
        "synthesis": "\n".join(lines) if by_doc else "No matching passages found across your documents.",
        "sources_compared": len(by_doc),
        "evidence": [
            {"document_id": c.document_id, "filename": fn, "page_number": c.page_number, "excerpt": c.content[:260]}
            for c, fn in rows
        ],
    }


# --- 8. Learning Path Generator ---
class LearningPathRequest(BaseModel):
    document_id: int


@router.post("/learning-path/generate")
def generate_learning_path(
    payload: LearningPathRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.scalar(select(Document).where(Document.id == payload.document_id, Document.user_id == user.id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    chunks = db.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == doc.id)
        .order_by(DocumentChunk.page_number.asc())
        .limit(24)
    ).all()

    milestones = []
    step_size = max(1, len(chunks) // 5)
    for idx in range(0, min(len(chunks), step_size * 5), step_size):
        ch = chunks[idx]
        kws = _extract_keywords(ch.content, limit=3)
        title = f"Module {len(milestones) + 1}: {', '.join(k.title() for k in kws[:2]) or f'Page {ch.page_number}'}"
        milestones.append(
            {
                "id": len(milestones) + 1,
                "title": title,
                "page_number": ch.page_number,
                "estimated_minutes": 15 + len(milestones) * 5,
                "completed": False,
            }
        )

    lp = LearningPath(
        user_id=user.id,
        document_id=doc.id,
        title=f"Learning Roadmap — {doc.filename}",
        milestones_json=milestones,
        completion_pct=0,
    )
    db.add(lp)
    db.commit()
    db.refresh(lp)
    return {"id": lp.id, "title": lp.title, "milestones": milestones, "completion_pct": 0}


@router.patch("/learning-path/{path_id}/progress")
def update_learning_path_progress(
    path_id: int,
    milestone_id: int,
    completed: bool = True,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lp = db.scalar(select(LearningPath).where(LearningPath.id == path_id, LearningPath.user_id == user.id))
    if not lp:
        raise HTTPException(status_code=404, detail="Learning path not found.")
    updated = []
    for m in lp.milestones_json:
        if m.get("id") == milestone_id:
            m = {**m, "completed": completed}
        updated.append(m)
    done = sum(1 for m in updated if m.get("completed"))
    pct = int((done / max(len(updated), 1)) * 100)
    lp.milestones_json = updated
    lp.completion_pct = pct
    db.commit()
    return {"completion_pct": pct, "milestones": updated}


# --- 9. Explain with Visuals ---
class ExplainVisualRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=500)
    diagram_type: str = "flowchart"
    document_id: int | None = None


@router.post("/explain-visual")
def explain_with_visuals(
    payload: ExplainVisualRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q_vec = embed_query(payload.topic)
    dist = DocumentChunk.embedding.cosine_distance(q_vec)
    stmt = (
        select(DocumentChunk, Document.filename)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(Document.user_id == user.id)
    )
    if payload.document_id is not None:
        stmt = stmt.where(Document.id == payload.document_id)
    hits = db.execute(stmt.order_by(dist.asc()).limit(4)).all()

    steps = []
    for c, fn in hits:
        kws = _extract_keywords(c.content, limit=2)
        label = _sanitize_mermaid_label(f"Page {c.page_number}: {' '.join(k.title() for k in kws)}", 32)
        steps.append(label)

    if not steps:
        steps = ["Upload Document", "Index Vectors", "Retrieve Passages", "Generate Visual"]

    lines = ["flowchart TD", f'  Root["{_sanitize_mermaid_label(payload.topic, 34)}"]']
    prev = "Root"
    for idx, st in enumerate(steps, start=1):
        nid = f"S{idx}"
        lines.append(f'  {prev} --> {nid}["{st}"]')
        prev = nid

    explanation = (
        f"Visual breakdown of '{payload.topic}' grounded in {len(hits)} retrieved passages."
        if hits
        else "Upload a document to ground visual explanations in your own material."
    )
    return {
        "explanation": explanation,
        "mermaid": "\n".join(lines),
        "citations": [
            {"document_id": c.document_id, "filename": fn, "page_number": c.page_number, "excerpt": c.content[:220]}
            for c, fn in hits
        ],
    }


# --- 10. Offline AI Engine Status ---
@router.get("/engine/status")
async def offline_engine_status():
    ollama_models: list[str] = []
    ollama_online = False
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            r = await client.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags")
            if r.status_code == 200:
                ollama_online = True
                ollama_models = [m.get("name", "") for m in r.json().get("models", [])]
    except Exception:
        pass

    return {
        "mode": "offline-first",
        "embedding_backend": embedding_backend_name(),
        "vector_store": "PostgreSQL pgvector (HNSW 384D)",
        "ollama_online": ollama_online,
        "ollama_models": ollama_models,
        "active_llm": f"ollama/{settings.ollama_model}" if ollama_online else "offline-extractive-engine",
        "cloud_fallback_configured": bool(settings.openai_api_key),
        "hardware": f"{platform.system()} {platform.machine()} (Python {platform.python_version()})",
    }
