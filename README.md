# DocuMind — Private Offline RAG Knowledge Base & Study Assistant

Upload PDFs, textbooks, lecture slides (`.pptx`), Word docs (`.docx`), or notes (`.txt`, `.md`) to build a searchable **pgvector** knowledge base on **Neon PostgreSQL**. Ask natural-language questions with exact **`[Page X]`** citations, auto-generate interactive flashcards and quizzes, and visualize **Mermaid.js** mind-map summaries.

## Tech Stack (Python Full-Stack)
- **Backend & Web Server:** Python 3.12 + FastAPI + Jinja2
- **Vector Database:** Neon PostgreSQL + `pgvector` (HNSW cosine similarity index)
- **Document Parsing:** `pypdf`, `python-pptx`, `python-docx`
- **Private Embeddings:** `sentence-transformers` (`all-MiniLM-L6-v2`, 384-dim) with automatic deterministic offline fallback
- **Study & RAG Engine:** Private-first local **Ollama** support + optional OpenAI fallback + built-in **100% offline extractive engine**
- **Mind-Map Visualization:** Mermaid.js

## Quick Start

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment:**
   Copy `.env.example` to `.env` and set your Neon PostgreSQL `DATABASE_URL`:
   ```bash
   cp .env.example .env
   ```

3. **Run the full-stack app:**
   ```bash
   python run.py
   ```
   Open `http://127.0.0.1:8000` in your browser.

## API Endpoints
- `GET /` — Full-stack Python web UI
- `GET /api/health` — Database & embedding backend status
- `GET /api/documents` — List indexed documents
- `POST /api/upload` — Upload, parse, chunk, embed, and store a document
- `DELETE /api/documents/{id}` — Remove a document and its vectors
- `POST /api/ask` — Semantic RAG Q&A with exact page citations
- `POST /api/study/flashcards` — Auto-generate page-cited flashcards
- `POST /api/study/quiz` — Auto-generate multiple-choice quiz
- `POST /api/study/mindmap` — Auto-generate Mermaid.js mind-map summary
