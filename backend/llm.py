from __future__ import annotations

import json
import logging
import re
from collections import Counter
from typing import Any

import httpx

from backend.config import settings

logger = logging.getLogger(__name__)

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "will", "into", "about", "which",
    "their", "there", "these", "those", "when", "where", "what", "who", "how",
    "why", "also", "such", "more", "most", "some", "many", "each", "other",
    "than", "then", "them", "they", "your", "our", "its", "may", "might", "could",
    "should", "would", "been", "being", "over", "under", "between", "through",
    "using", "used", "use", "one", "two", "three", "page", "slide", "chapter",
}


_cached_ollama_model: str | None = None


async def _resolve_ollama_model(client: httpx.AsyncClient) -> str | None:
    """Auto-detect an installed Ollama model (prefers configured model, else first available)."""
    global _cached_ollama_model
    try:
        r = await client.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags", timeout=2.5)
        if r.status_code == 200:
            names = [m.get("name", "") for m in r.json().get("models", []) if m.get("name")]
            if not names:
                _cached_ollama_model = None
                return None
            if settings.ollama_model in names:
                _cached_ollama_model = settings.ollama_model
                return _cached_ollama_model
            # Match prefix (e.g. llama3.2 -> llama3.2:1b)
            for n in names:
                if n.startswith(settings.ollama_model):
                    _cached_ollama_model = n
                    return _cached_ollama_model
            _cached_ollama_model = names[0]
            return _cached_ollama_model
    except Exception:
        return None
    return None


async def _call_ollama(prompt: str, system: str = "") -> tuple[str | None, str | None]:
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            model_name = await _resolve_ollama_model(client)
            if not model_name:
                return None, None
            resp = await client.post(
                f"{settings.ollama_base_url.rstrip('/')}/api/generate",
                json={
                    "model": model_name,
                    "prompt": prompt,
                    "system": system,
                    "stream": False,
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                text = (data.get("response") or "").strip()
                if text:
                    return text, model_name
    except Exception:
        return None, None
    return None, None


async def _call_openai(prompt: str, system: str = "") -> str | None:
    if not settings.openai_api_key:
        return None
    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_model,
                    "messages": [
                        {"role": "system", "content": system or "You are DocuMind, a precise study assistant."},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.2,
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                return data["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        logger.warning("OpenAI call failed: %s", exc)
    return None


async def _generate_llm(prompt: str, system: str = "") -> tuple[str | None, str]:
    """Try local private Ollama first (auto-detecting any installed model), then optional OpenAI, else offline engine."""
    ollama_out, model_name = await _call_ollama(prompt, system)
    if ollama_out:
        return ollama_out, f"ollama/{model_name}"

    openai_out = await _call_openai(prompt, system)
    if openai_out:
        return openai_out, f"openai/{settings.openai_model}"

    return None, "offline-extractive-engine"


def _split_sentences(text: str) -> list[str]:
    raw = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [s.strip() for s in raw if len(s.strip()) >= 35]


def _extract_keywords(text: str, limit: int = 8) -> list[str]:
    words = re.findall(r"\b[A-Za-z][A-Za-z0-9\-]{3,}\b", text)
    counts = Counter(w.lower() for w in words if w.lower() not in STOPWORDS)
    return [w for w, _ in counts.most_common(limit)]


def _extract_json_block(raw: str) -> Any | None:
    match = re.search(r"(\[.*\]|\{.*\})", raw, flags=re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except Exception:
        return None


GREETINGS = {"hi", "hello", "hey", "hii", "yo", "good morning", "good afternoon", "good evening"}


async def answer_question(question: str, chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate a grounded, conversational RAG answer with exact [Page X] citations."""
    q_clean = re.sub(r"[^a-z0-9 ]+", "", question.lower()).strip()

    # Handle casual greetings naturally like a real AI assistant
    if q_clean in GREETINGS or q_clean in {"who are you", "what can you do", "help"}:
        llm_hi, engine = await _generate_llm(
            f"The user said: '{question}'. Reply warmly and concisely as DocuMind, a private offline AI knowledge & study assistant. Mention they can ask questions about their uploaded PDFs/docs, run OCR on scanned files, or generate flashcards, quizzes, mind-maps, and knowledge graphs.",
            system="You are DocuMind, a friendly, concise private offline AI assistant.",
        )
        return {
            "answer": llm_hi
            or (
                "Hello! I'm **DocuMind**, your private offline AI knowledge base and study assistant.\n\n"
                "Ask me anything about your uploaded documents and I'll answer with exact **[Page X]** citations — "
                "or switch tabs to generate **Flashcards**, **Quizzes**, **Mermaid Mind-Maps**, or explore the **AI Studio** (Knowledge Graph, AI Tutor, and Multi-Document Research)."
            ),
            "citations": [],
            "engine": engine,
        }

    # Separate real indexed text chunks from scanned-PDF placeholder notices
    valid_chunks = [c for c in chunks if "Scanned/Image PDF:" not in c.get("content", "")]
    has_strong_doc_match = bool(valid_chunks) and max(float(c.get("similarity", 0.0)) for c in valid_chunks) >= 0.08

    # If no relevant document text matched, answer directly as a smart offline AI assistant!
    if not has_strong_doc_match:
        ocr_note = ""
        if chunks and not valid_chunks and any(w in q_clean for w in ("pdf", "report", "document", "page", "file", "summary", "summarize")):
            fname = chunks[0].get("filename", "your PDF")
            ocr_note = (
                f"\n\n*Tip: **{fname}** is a scanned PDF — open it in the Document Reader and click **Run OCR Scan** so I can read and cite its pages.*"
            )

        llm_general, engine = await _generate_llm(
            question,
            system=(
                "You are DocuMind, a private offline AI knowledge base and study assistant created by Kavati John Shreyan, "
                "a Computer Science and Engineering (CSE) student, as part of the AetherMind DocuMind project. "
                "Never invent fake team members or companies. Answer clearly, accurately, and concisely."
            ),
        )
        if llm_general:
            return {"answer": llm_general + ocr_note, "citations": [], "engine": engine}

        return {
            "answer": (
                "I'm DocuMind, your private offline AI assistant. "
                "Upload a text document or run **OCR Scan** on a scanned PDF to ask document-specific questions with exact page citations."
                + ocr_note
            ),
            "citations": [],
            "engine": "offline-extractive-engine",
        }

    chunks = valid_chunks

    context_blocks = []
    for c in chunks:
        context_blocks.append(
            f"[Source: {c['filename']} | Page {c['page_number']}]\n{c['content']}"
        )
    context_text = "\n\n---\n\n".join(context_blocks)

    prompt = (
        "Answer the user's question using ONLY the provided document excerpts. "
        "Cite exact page numbers inline like [Page 3]. If the answer is not in the excerpts, say so.\n\n"
        f"Question: {question}\n\n"
        f"Excerpts:\n{context_text}\n\n"
        "Answer:"
    )
    llm_text, engine = await _generate_llm(
        prompt,
        system="You are DocuMind, a private RAG study assistant. Always include exact [Page X] citations.",
    )

    citations = [
        {
            "document_id": c["document_id"],
            "filename": c["filename"],
            "page_number": c["page_number"],
            "similarity": round(float(c.get("similarity", 0.0)), 3),
            "excerpt": c["content"][:320] + ("..." if len(c["content"]) > 320 else ""),
        }
        for c in chunks
    ]

    if llm_text:
        return {"answer": llm_text, "citations": citations, "engine": engine}

    # Offline extractive synthesis with exact page citations
    q_terms = {w.lower() for w in re.findall(r"\b[a-zA-Z0-9]{3,}\b", question) if w.lower() not in STOPWORDS}
    scored_sentences: list[tuple[float, int, str, str]] = []
    for c in chunks:
        for sent in _split_sentences(c["content"]):
            s_terms = set(re.findall(r"\b[a-zA-Z0-9]{3,}\b", sent.lower()))
            overlap = len(q_terms & s_terms)
            score = overlap * 2.0 + float(c.get("similarity", 0.0))
            scored_sentences.append((score, c["page_number"], c["filename"], sent))

    scored_sentences.sort(key=lambda x: x[0], reverse=True)
    top_sents = scored_sentences[:4]

    if not top_sents:
        top = chunks[0]
        answer = f"{top['content'][:450]} [Page {top['page_number']}]"
    else:
        lines = [f"- {sent} **[Page {page}]**" for _, page, _, sent in top_sents]
        answer = "Based on your indexed documents:\n\n" + "\n".join(lines)

    return {"answer": answer, "citations": citations, "engine": engine}


async def generate_flashcards(
    doc_title: str,
    chunks: list[dict[str, Any]],
    count: int = 8,
) -> dict[str, Any]:
    """Generate study flashcards with exact page citations."""
    sample_text = "\n\n".join(
        f"[Page {c['page_number']}] {c['content']}" for c in chunks[:12]
    )
    prompt = (
        f"Create {count} concise study flashcards from the document '{doc_title}'. "
        "Return ONLY a JSON array of objects with keys: front, back, page (integer).\n\n"
        f"{sample_text[:6000]}"
    )
    llm_text, engine = await _generate_llm(prompt)
    if llm_text:
        parsed = _extract_json_block(llm_text)
        if isinstance(parsed, list) and parsed:
            cards = [
                {
                    "front": str(item.get("front", "")).strip(),
                    "back": str(item.get("back", "")).strip(),
                    "page": int(item.get("page", 1)),
                }
                for item in parsed[:count]
                if item.get("front") and item.get("back")
            ]
            if cards:
                return {"cards": cards, "engine": engine}

    # Offline heuristic flashcard builder
    cards: list[dict[str, Any]] = []
    seen_fronts: set[str] = set()
    for c in chunks:
        for sent in _split_sentences(c["content"]):
            if len(cards) >= count:
                break
            # Look for definition patterns: "X is Y", "X refers to Y", "X: Y"
            m = re.match(
                r"^([A-Z][A-Za-z0-9 \-\(\)]{2,45}?)\s+(?:is|are|refers to|means|represents|:)\s+(.{25,220})$",
                sent,
            )
            if m:
                term, definition = m.group(1).strip(), m.group(2).strip()
                front = f"What is {term}?"
            else:
                kws = _extract_keywords(sent, limit=2)
                if not kws:
                    continue
                front = f"Explain the concept of '{kws[0].title()}' (Page {c['page_number']})"
                definition = sent

            if front.lower() not in seen_fronts:
                seen_fronts.add(front.lower())
                cards.append(
                    {
                        "front": front,
                        "back": definition,
                        "page": c["page_number"],
                    }
                )
        if len(cards) >= count:
            break

    return {"cards": cards, "engine": "offline-extractive-engine"}


async def generate_quiz(
    doc_title: str,
    chunks: list[dict[str, Any]],
    count: int = 5,
) -> dict[str, Any]:
    """Generate multiple-choice quiz questions with explanations and page citations."""
    sample_text = "\n\n".join(
        f"[Page {c['page_number']}] {c['content']}" for c in chunks[:12]
    )
    prompt = (
        f"Create {count} multiple-choice quiz questions from '{doc_title}'. "
        "Return ONLY a JSON array of objects with keys: "
        "question (str), options (list of 4 strings), answer_index (0-3), explanation (str), page (int).\n\n"
        f"{sample_text[:6000]}"
    )
    llm_text, engine = await _generate_llm(prompt)
    if llm_text:
        parsed = _extract_json_block(llm_text)
        if isinstance(parsed, list) and parsed:
            questions = []
            for item in parsed[:count]:
                opts = item.get("options") or []
                if item.get("question") and isinstance(opts, list) and len(opts) >= 2:
                    questions.append(
                        {
                            "question": str(item["question"]),
                            "options": [str(o) for o in opts[:4]],
                            "answer_index": int(item.get("answer_index", 0)) % len(opts[:4]),
                            "explanation": str(item.get("explanation", "")),
                            "page": int(item.get("page", 1)),
                        }
                    )
            if questions:
                return {"questions": questions, "engine": engine}

    # Offline cloze-style multiple choice generator
    all_text = " ".join(c["content"] for c in chunks[:20])
    vocab = [w.title() for w in _extract_keywords(all_text, limit=30)]
    questions: list[dict[str, Any]] = []

    for c in chunks:
        for sent in _split_sentences(c["content"]):
            if len(questions) >= count:
                break
            kws = _extract_keywords(sent, limit=3)
            target = next((k for k in kws if len(k) >= 5), None)
            if not target:
                continue
            blanked = re.sub(rf"\b{re.escape(target)}\b", "______", sent, count=1, flags=re.IGNORECASE)
            if "______" not in blanked:
                continue

            distractors = [v for v in vocab if v.lower() != target.lower()][:3]
            while len(distractors) < 3:
                distractors.append(f"Concept {len(distractors) + 1}")

            options = [target.title()] + distractors
            # Deterministic rotate so answer isn't always index 0
            shift = len(questions) % len(options)
            options = options[shift:] + options[:shift]
            answer_index = options.index(target.title())

            questions.append(
                {
                    "question": f"Fill in the blank (Page {c['page_number']}): {blanked}",
                    "options": options,
                    "answer_index": answer_index,
                    "explanation": f"From Page {c['page_number']}: {sent}",
                    "page": c["page_number"],
                }
            )
        if len(questions) >= count:
            break

    return {"questions": questions, "engine": "offline-extractive-engine"}


def _sanitize_mermaid_label(text: str, max_len: int = 44) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 \-:,\.]", "", text).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 1].rsplit(" ", 1)[0] + "..."
    return cleaned or "Topic"


async def generate_mindmap(doc_title: str, chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate a Mermaid.js mindmap diagram summarizing the document."""
    sample_text = "\n\n".join(
        f"[Page {c['page_number']}] {c['content']}" for c in chunks[:10]
    )
    prompt = (
        f"Create a clean Mermaid.js mindmap summarizing '{doc_title}'. "
        "Start with `mindmap` on the first line and `  root((Title))` on the second line. "
        "Use 4-6 main branches with 2-3 short leaf nodes each. Return ONLY the Mermaid code.\n\n"
        f"{sample_text[:5000]}"
    )
    llm_text, engine = await _generate_llm(prompt)
    if llm_text:
        # Strip markdown fences if present
        cleaned = re.sub(r"^```(?:mermaid)?\s*|\s*```$", "", llm_text.strip(), flags=re.MULTILINE)
        if cleaned.lstrip().startswith("mindmap"):
            return {"mermaid": cleaned.strip(), "engine": engine}

    # Offline structured Mermaid mindmap builder grouped by pages & key concepts
    root_label = _sanitize_mermaid_label(doc_title.rsplit(".", 1)[0], 36)
    lines = ["mindmap", f"  root(({root_label}))"]

    # Group chunks by page
    by_page: dict[int, list[str]] = {}
    for c in chunks[:18]:
        by_page.setdefault(c["page_number"], []).append(c["content"])

    for page_num, texts in list(by_page.items())[:6]:
        combined = " ".join(texts)
        kws = _extract_keywords(combined, limit=4)
        branch_title = f"Page {page_num} - {kws[0].title()}" if kws else f"Page {page_num}"
        lines.append(f"    {_sanitize_mermaid_label(branch_title, 34)}")
        for kw in kws[1:4]:
            lines.append(f"      {_sanitize_mermaid_label(kw.title(), 32)}")

    return {"mermaid": "\n".join(lines), "engine": "offline-extractive-engine"}
