# What Is DocuMind About?

**Project Name:** DocuMind — Private Offline RAG Knowledge Base & Study Assistant  
**Creator:** Kavati John Shreyan (Computer Science & Engineering Student)  
**Live Application:** [https://aethermind-documind.onrender.com/](https://aethermind-documind.onrender.com/)  
**GitHub Repository:** [https://github.com/KAVATIJOHNSHREYAN/AETHERMIND-DOCUMIND](https://github.com/KAVATIJOHNSHREYAN/AETHERMIND-DOCUMIND)

---

## 1. Executive Summary

**DocuMind** is a production-grade, **Python full-stack AI knowledge base and study assistant** designed around **Retrieval-Augmented Generation (RAG)**, **vector search (`pgvector` on Neon PostgreSQL)**, and **offline-first AI processing**.

Instead of relying on generic cloud chatbots that hallucinate or expose private study/company files, DocuMind lets users upload their own **PDFs, scanned reports, textbooks, lecture slides (`.pptx`), Word documents (`.docx`), spreadsheets/data (`.csv`, `.json`), Markdown, notes, and images**. Every file is parsed (with built-in **offline neural OCR** for scanned PDFs and photos), split into overlapping semantic chunks, converted into **384-dimensional vector embeddings**, and indexed inside **Neon PostgreSQL (`pgvector` with HNSW indexing)**.

Users can then converse with their documents and receive **grounded answers with exact `[Page X]` citations**, click any citation to jump directly to that exact page in the built-in **Visual Document Reader**, and automatically transform their documents into **Flashcards, Interactive Quizzes, Mermaid.js Mind-Maps, Knowledge Graphs, Learning Roadmaps, and Cross-Document Research Syntheses**.

---

## 2. The Problem It Solves

Students, researchers, and professionals constantly deal with large, unstructured collections of PDFs, scanned project reports, lecture decks, and technical manuals:
- **Keyword search fails** when you remember a concept but not the exact wording.
- **Scanned PDFs and images** have no selectable text layer and cannot be searched at all.
- **Standard AI chatbots hallucinate** and rarely show *which exact page* of your document supports an answer.
- **Privacy concerns** prevent uploading confidential notes, reports, or internal documentation to third-party cloud AI tools.

**DocuMind solves all four** in a single, unified, white-and-blue SaaS web application built 100% in Python.

---

## 3. Core Capabilities & Features

### A. Universal Document Ingestion & Offline Neural OCR
- **All File Types Supported:** PDF, DOCX (paragraphs + tables), PPTX (slides + tables + speaker notes), CSV, JSON, Markdown, TXT, code files, and images (`.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.tiff`).
- **High-Precision Offline OCR (`PyMuPDF` + `RapidOCR ONNX Runtime`):** Automatically detects scanned/image-only PDF pages and uploaded photos, enhances contrast and sharpness, extracts text locally on CPU without external binaries, and indexes it into `pgvector`.
- **On-Demand OCR Scan:** Users can also trigger a full OCR re-scan directly from the Document Reader on any existing PDF or image, automatically creating a new version in the Document Timeline.

### B. Grounded RAG Q&A ("Ask & Cite") & Semantic Search
- **pgvector HNSW Similarity Search:** Queries are embedded into 384D vectors and matched against indexed chunks using PostgreSQL cosine distance (`<=>`).
- **Exact `[Page X]` Citations:** Every document-grounded answer includes clickable citation cards showing the filename, page number, similarity score, and source excerpt.
- **Offline-First AI Engine:** Automatically detects and runs local **Ollama** models (e.g., `llama3.2:1b`) for conversational AI answers, supports optional cloud LLM fallback (`OPENAI_API_KEY`), and includes a built-in zero-dependency **offline extractive engine** so the app works even with no LLM running.
- **Dedicated Semantic Search Engine:** Search by meaning across all documents with file-type filters and cosine similarity scores.

### C. Built-In Visual Document Reader with Notes & Bookmarks
- **Native Visual PDF & Image Viewer:** Renders PDFs (including scanned PDFs) and images natively inside the reader modal with instant `#page=X` jumping from citations and page thumbnails.
- **Page Bookmarks & Notes:** Bookmark any page or attach study notes directly to specific pages, persisted in Neon PostgreSQL (`doc_bookmarks`, `doc_notes`) and accessible from **History & Bookmarks**.

### D. AI Study Modes & 8 Export Formats
- **Auto-Generated Flashcards:** Click-to-flip study cards with page citations.
- **Interactive Quiz Mode:** Auto-generated multiple-choice quizzes with instant grading, score tracking, and page-cited explanations.
- **Interactive Mermaid.js Mind-Maps:** Visual concept hierarchies rendered live in pure blue styling.
- **Full Export Suite:** Export study artifacts into **PDF, DOCX, Markdown (`.md`), CSV, JSON, Mermaid code, SVG, and PNG**.

### E. Enterprise AI Studio (10 Advanced Capabilities)
1. **Knowledge Graph:** Extracts entities/concepts and co-occurrence relationships into `doc_kg_nodes` & `doc_kg_edges` and visualizes them as a network graph.
2. **Socratic AI Tutor Mode:** Teaches concepts step-by-step from retrieved passages, provides hints, evaluates user answers, and tracks mastery scores (`doc_tutor_sessions`).
3. **Document Timeline:** Tracks version snapshots (`doc_versions`) with page/chunk counts and change summaries.
4. **Interactive Mermaid Mind Maps:** Dynamic mind-map generation with SVG/PNG/PDF/Markdown exports.
5. **Study Command Center & Analytics:** Interactive **Chart.js** dashboard displaying document counts, indexed chunks, storage usage, average RAG latency, study artifacts breakdown, mastery scores, and recent query history.
6. **Semantic Workspaces:** Automatically clusters uploaded documents by meaning using cosine similarity of their mean `pgvector` embeddings (`doc_semantic_workspaces`).
7. **Multi-Document AI Research Assistant:** Compares and synthesizes evidence across multiple uploaded documents simultaneously with exact `[Filename | Page X]` citations.
8. **Learning Path Generator:** Breaks documents into structured study milestones with estimated completion times, direct page-reader links, and progress tracking (`doc_learning_paths`).
9. **Explain with Visuals:** Generates Mermaid flowcharts grounded in retrieved document passages.
10. **Offline AI Engine Monitor:** Live status of local Ollama models, embedding backend, vector store, and host hardware.

### F. Security, Multi-Tenant Authentication & Settings
- **Authentication:** Secure user registration, login, logout, PBKDF2-SHA256 salted password hashing, JWT `HttpOnly` cookie sessions, and isolated per-user storage.
- **Security Controls:** Filename sanitization (path-traversal protection), upload size enforcement, sliding-window API rate limiting, security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), and audit logging (`doc_audit_logs`).
- **Workspace Settings:** Per-user persisted configuration (`user_settings`) for retrieval depth (`top_k`), chunk size, chunk overlap, similarity threshold, citation format, and default export format.

---

## 4. Technical Architecture (Python Full-Stack)

| Layer | Technology |
| :--- | :--- |
| **Backend & Web Framework** | Python 3.12, FastAPI, Jinja2 Templates, Uvicorn |
| **Database & Vector Search** | Neon PostgreSQL + `pgvector` (384-dim `Vector`, HNSW cosine index) |
| **ORM & Migrations** | SQLAlchemy 2.0 ORM + Alembic (`alembic.ini`, `alembic/env.py`) |
| **Document Parsing & OCR** | `pypdf`, `PyMuPDF` (`fitz`), `RapidOCR` (`onnxruntime`), `python-docx`, `python-pptx`, `Pillow` |
| **AI & Embeddings** | Local Ollama auto-detection, optional OpenAI fallback, offline extractive engine, `sentence-transformers` / deterministic 384D offline embeddings |
| **Frontend & Visualization** | Crisp White-and-Blue SaaS UI (HTML5, Custom CSS, Vanilla JS), **Mermaid.js**, **Chart.js** |
| **Cloud Deployment** | Render (`render.yaml`, `requirements-render.txt`) + Neon Serverless PostgreSQL |

---

## 5. End-to-End Pipeline Flow

```text
Upload File (PDF / Scanned PDF / DOCX / PPTX / Image / CSV / JSON / MD / TXT)
       │
       ▼
Sanitize Filename & Save Original File (for Visual Document Reader)
       │
       ▼
Extract Page-by-Page Text (Native Parsers + Auto Offline RapidOCR for Scans/Images)
       │
       ▼
Intelligent Overlapping Chunking (Preserving Exact 1-Indexed Page Numbers)
       │
       ▼
Generate 384-Dim Vector Embeddings & Store in Neon PostgreSQL (pgvector HNSW)
       │
       ▼
Query / Study Action ──► pgvector Cosine Search ──► Grounded Answer + [Page X] Citations
                                                 ├──► Flashcards / Quiz / Mind-Map (8 Export Formats)
                                                 ├──► Knowledge Graph / AI Tutor / Learning Path
                                                 └──► Real-Time Analytics & Activity History
```

---

## 6. Live Demo & Local Execution

- **Live Deployment:** [https://aethermind-documind.onrender.com/](https://aethermind-documind.onrender.com/)
- **Run Locally:**
  ```bash
  pip install -r requirements.txt
  cp .env.example .env   # Add your Neon DATABASE_URL
  python run.py
  ```
  Open `http://127.0.0.1:8000` in your browser.
