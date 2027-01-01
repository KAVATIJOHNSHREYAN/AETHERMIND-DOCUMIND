# 01 — Full-Stack System Architecture

```mermaid
flowchart TD
    classDef ui fill:#e0f2fe,stroke:#0284c7,stroke-width:2px,color:#0c4a6e
    classDef api fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef ai fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef db fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f
    classDef sec fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#7f1d1d

    U["Browser Client (White & Blue SaaS UI)<br/>Jinja2 + CSS + Vanilla JS + Mermaid.js + Chart.js"]:::ui

    subgraph FASTAPI["FastAPI Backend (Python 3.12 + Uvicorn)"]
        MW["Security Headers & Rate Limiter Middleware"]:::sec
        R_AUTH["Auth Router<br/>/api/auth/*"]:::api
        R_DOC["Documents & OCR Router<br/>/api/upload, /api/documents/*"]:::api
        R_RAG["RAG & Semantic Search Router<br/>/api/ask, /api/search"]:::api
        R_STUDY["Study & Exports Router<br/>/api/study/*"]:::api
        R_ADV["Enterprise AI Studio Router<br/>/api/advanced/*"]:::api
        R_AN["Analytics, History & Settings<br/>/api/analytics, /api/history, /api/settings"]:::api
    end

    subgraph ENGINES["Offline-First AI & Document Engines"]
        OCR["Offline Neural OCR<br/>PyMuPDF + RapidOCR ONNX"]:::ai
        EMB["384D Embedding Engine<br/>SentenceTransformers / Offline Hash"]:::ai
        LLM["LLM Router<br/>Local Ollama -> OpenAI -> Offline Extractive"]:::ai
    end

    subgraph STORAGE["Data & Storage Layer"]
        NEON[("Neon PostgreSQL + pgvector<br/>SQLAlchemy 2.0 + HNSW Cosine Index")]:::db
        FILES[("Local File Store<br/>uploads/ for Visual PDF & Image Reader")]:::db
    end

    U --> MW
    MW --> R_AUTH & R_DOC & R_RAG & R_STUDY & R_ADV & R_AN

    R_DOC --> OCR --> EMB
    R_RAG --> EMB & LLM
    R_STUDY --> LLM
    R_ADV --> EMB & LLM

    R_AUTH & R_DOC & R_RAG & R_STUDY & R_ADV & R_AN --> NEON
    R_DOC --> FILES
```
