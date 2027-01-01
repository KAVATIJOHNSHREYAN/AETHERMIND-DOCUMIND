# DocuMind — Private Offline RAG Knowledge Base & Study Assistant

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render-0f62fe?style=for-the-badge&logo=render&logoColor=white)](https://aethermind-documind.onrender.com/)
[![Python](https://img.shields.io/badge/Python-3.12-2563eb?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Full%20Stack-0284c7?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Neon PostgreSQL](https://img.shields.io/badge/Neon-pgvector-16a34a?style=for-the-badge&logo=postgresql&logoColor=white)](https://neon.tech/)
[![License](https://img.shields.io/badge/License-MIT-0f172a?style=for-the-badge)](./LICENSE)

> **Live Application:** [https://aethermind-documind.onrender.com/](https://aethermind-documind.onrender.com/)  
> **Created by:** **Kavati John Shreyan** — Computer Science & Engineering (CSE) Student  
> **Detailed Overview:** See [`WHAT IS THE PROJECT ABOUT.md`](./WHAT%20IS%20THE%20PROJECT%20ABOUT.md)

---

## Overview

**DocuMind** is a production-grade, **Python full-stack AI knowledge base and study assistant** built with **FastAPI**, **Jinja2**, **SQLAlchemy 2.0**, **Alembic**, **Neon PostgreSQL (`pgvector`)**, **offline neural OCR (`PyMuPDF` + `RapidOCR`)**, and **Mermaid.js**.

Upload PDFs, scanned project reports, textbooks, lecture slides (`.pptx`), Word docs (`.docx`), spreadsheets/data (`.csv`, `.json`), Markdown, notes, or images. DocuMind parses and OCRs every page, chunks text while preserving exact 1-indexed page numbers, stores **384-dimensional vector embeddings** in **Neon `pgvector` (HNSW cosine index)**, and powers:

- **Grounded RAG Q&A ("Ask & Cite")** with exact clickable **`[Page X]`** citations
- **Built-In Visual Document Reader** (native PDF & image rendering + page bookmarks & notes)
- **Interactive Study Modes** (3D flip Flashcards, scored Quiz Mode, Mermaid.js Mind-Maps)
- **Enterprise AI Studio** (Knowledge Graph, Socratic AI Tutor, Multi-Document Research Assistant, Learning Path Generator, Explain with Visuals, Semantic Workspaces, Document Timeline, and Offline AI Engine Monitor)
- **8 Export Formats** (PDF, DOCX, Markdown, CSV, JSON, Mermaid, SVG, PNG)
- **Multi-Tenant Authentication & Enterprise Security** (JWT `HttpOnly` cookies, PBKDF2-SHA256 hashing, rate limiting, security headers, audit logs)

---

## Visual Architecture & Flowcharts

All high-DPI coloured flowcharts are available in the [`FLOWCHARTS/`](./FLOWCHARTS/README.md) directory.

### Full-Stack System Architecture
![System Architecture](./FLOWCHARTS/01_SYSTEM_ARCHITECTURE.png)

### Document Ingestion & Offline OCR Pipeline
![Ingestion & OCR Pipeline](./FLOWCHARTS/02_INGESTION_AND_OCR_PIPELINE.png)

### RAG "Ask & Cite" Query Pipeline
![RAG Ask & Cite Flow](./FLOWCHARTS/03_RAG_ASK_AND_CITE_FLOW.png)

---

## Key Features

| Category | Capabilities |
| :--- | :--- |
| **Universal Ingestion & OCR** | Supports PDF, scanned PDFs, DOCX (paragraphs + tables), PPTX (slides + tables + notes), CSV, JSON, MD, TXT, code, and images. Built-in offline neural OCR (`PyMuPDF` + `RapidOCR ONNX Runtime`) with auto-OCR on upload and on-demand **Run OCR Scan** in the reader. |
| **RAG Q&A & Semantic Search** | 384D `pgvector` HNSW cosine similarity search, exact `[Page X]` citation cards, clickable jump-to-page reader, and dedicated Semantic Search with file-type filtering. |
| **Offline-First AI Engine** | Auto-detects local **Ollama** models (e.g., `llama3.2:1b`), supports optional OpenAI fallback, and includes a built-in zero-dependency offline extractive engine. |
| **Interactive Study Modes** | Auto-generated Flashcards (click-to-flip), Quiz Mode (MCQs with instant grading & explanations), and interactive Mermaid.js Mind-Maps. |
| **Enterprise AI Studio** | Knowledge Graph, Socratic AI Tutor (hints + answer grading + mastery score), Multi-Document Research Assistant, Learning Path Generator, Explain with Visuals, Semantic Workspaces (cosine clustering), and Document Timeline. |
| **Document Reader & Organization** | Native visual PDF/image viewer, Collections/Folders, page Bookmarks, page Notes, and History & Bookmarks tab. |
| **8 Export Formats** | Download study artifacts as **PDF**, **DOCX**, **Markdown**, **CSV**, **JSON**, **Mermaid**, **SVG**, and **PNG**. |
| **Analytics & Settings** | Real-time **Chart.js** analytics dashboard (documents, chunks, storage, latency, artifacts, query history) and per-user persisted RAG settings (`top_k`, chunk size, overlap, similarity threshold, citation & export defaults). |
| **Security & Auth** | User registration/login/logout, PBKDF2-SHA256 password hashing, JWT `HttpOnly` cookie sessions, multi-tenant data isolation, filename sanitization, upload size limits, rate limiting, security headers, and audit logging. |

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI, Uvicorn, Jinja2, Pydantic v2
- **Database & Vector Index:** Neon Serverless PostgreSQL + `pgvector` (`Vector(384)`, HNSW index), SQLAlchemy 2.0 ORM, Alembic
- **Document Parsing & OCR:** `pypdf`, `PyMuPDF` (`fitz`), `rapidocr-onnxruntime`, `python-docx`, `python-pptx`, `Pillow`
- **Embeddings & LLM:** Local Ollama auto-detection, optional OpenAI API, `sentence-transformers` / deterministic 384D offline embeddings
- **Frontend:** Crisp White-and-Blue SaaS UI (HTML5, Custom CSS, Vanilla JS), Mermaid.js, Chart.js
- **Deployment:** Render (`render.yaml`, `requirements-render.txt`) + Neon PostgreSQL

---

## Project Structure

```text
AETHERMIND DOCUMIND/
├── alembic/                    # Alembic database migration environment
├── alembic.ini                 # Alembic configuration
├── backend/
│   ├── core/
│   │   ├── config.py           # Pydantic settings & environment config
│   │   └── security.py         # PBKDF2-SHA256, JWT cookies, rate limiter, sanitization
│   ├── db/
│   │   ├── models.py           # SQLAlchemy 2.0 ORM models + pgvector Vector(384)
│   │   └── session.py          # DB engine, session dependency & schema init
│   ├── routers/
│   │   ├── auth.py             # Register, login, logout, current user
│   │   ├── documents.py        # Upload, OCR scan, visual file serving, folders, pages
│   │   ├── rag.py              # Ask & Cite RAG + Semantic Search
│   │   ├── study.py            # Flashcards, Quiz, Mind-Map, saved artifacts & exports
│   │   ├── advanced.py         # Enterprise AI Studio (10 advanced capabilities)
│   │   ├── analytics.py        # Real-time metrics & query logs
│   │   ├── settings.py         # Per-user persisted RAG settings
│   │   └── workspace.py        # Notes, Bookmarks & History
│   ├── services/
│   │   ├── ocr.py              # Offline neural OCR (PyMuPDF + RapidOCR)
│   │   └── exports.py          # PDF, DOCX, Markdown, CSV & JSON exporters
│   ├── embeddings.py           # 384D vector embedding engine
│   ├── ingestion.py            # Multi-format parser, auto-OCR & overlapping chunker
│   ├── llm.py                  # Offline-first LLM router (Ollama / OpenAI / Extractive)
│   └── main.py                 # FastAPI application entrypoint & middleware
├── FLOWCHARTS/                 # High-DPI coloured PNG architecture & workflow diagrams
├── static/
│   ├── style.css               # Crisp white-and-blue SaaS stylesheet
│   └── app.js                  # Interactive frontend, Mermaid, Chart.js & Reader
├── templates/
│   └── index.html              # Full-stack Jinja2 SaaS interface
├── requirements.txt            # Full local dependencies
├── requirements-render.txt     # Lightweight dependencies for Render deployment
├── render.yaml                 # Render 1-click Blueprint configuration
├── run.py                      # Local Uvicorn launcher
└── WHAT IS THE PROJECT ABOUT.md
```

---

## API Reference

| Group | Endpoints |
| :--- | :--- |
| **Web UI & Health** | `GET /`, `GET /api/health` |
| **Authentication** | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` |
| **Documents & OCR** | `GET /api/documents`, `POST /api/upload`, `PATCH /api/documents/{id}`, `DELETE /api/documents/{id}`, `GET /api/documents/{id}/pages`, `GET /api/documents/{id}/file`, `POST /api/documents/{id}/ocr` |
| **Collections** | `GET /api/folders`, `POST /api/folders`, `DELETE /api/folders/{id}` |
| **RAG & Search** | `POST /api/ask`, `POST /api/search` |
| **Study & Exports** | `POST /api/study/flashcards`, `POST /api/study/quiz`, `POST /api/study/mindmap`, `GET /api/study/artifacts`, `PATCH /api/study/artifacts/{id}`, `GET /api/study/artifacts/{id}/export?fmt=pdf\|docx\|markdown\|csv\|json` |
| **Enterprise AI Studio** | `POST /api/advanced/knowledge-graph/build`, `GET /api/advanced/knowledge-graph`, `POST /api/advanced/tutor/step`, `GET /api/advanced/timeline/{id}`, `POST /api/advanced/timeline/{id}/snapshot`, `GET /api/advanced/command-center`, `POST /api/advanced/workspaces/cluster`, `POST /api/advanced/research/compare`, `POST /api/advanced/learning-path/generate`, `PATCH /api/advanced/learning-path/{id}/progress`, `POST /api/advanced/explain-visual`, `GET /api/advanced/engine/status` |
| **Workspace & Analytics** | `GET /api/analytics`, `GET /api/history`, `GET/POST/DELETE /api/notes`, `GET/POST/DELETE /api/bookmarks`, `GET/PUT /api/settings` |

---

## Local Setup

1. **Clone the repository:**
   ```bash
   git clone https://github.com/KAVATIJOHNSHREYAN/AETHERMIND-DOCUMIND.git
   cd AETHERMIND-DOCUMIND
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Set `DATABASE_URL` to your Neon PostgreSQL URI (with `pgvector` enabled).

4. *(Optional)* **Enable 100% offline conversational LLM via Ollama:**
   ```bash
   ollama pull llama3.2:1b
   ```

5. **Run the application:**
   ```bash
   python run.py
   ```
   Open **http://127.0.0.1:8000** in your browser.

---

## Deploy on Render

This repository includes [`render.yaml`](./render.yaml) and [`requirements-render.txt`](./requirements-render.txt) for 1-click deployment:

1. Open [Render Dashboard](https://dashboard.render.com) → **New +** → **Blueprint** (or **Web Service**).
2. Connect **`KAVATIJOHNSHREYAN/AETHERMIND-DOCUMIND`**.
3. Set **`DATABASE_URL`** to your Neon PostgreSQL connection string and **`PYTHON_VERSION`** = `3.12.10`.
4. Deploy — Render builds and serves DocuMind over HTTPS automatically.

---

## Author

**Kavati John Shreyan**  
Computer Science & Engineering (CSE) Student  
GitHub: [@KAVATIJOHNSHREYAN](https://github.com/KAVATIJOHNSHREYAN)

## License

Licensed under the [MIT License](./LICENSE).
