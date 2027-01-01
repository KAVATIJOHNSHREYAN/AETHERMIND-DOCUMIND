# 02 — Document Ingestion & Offline OCR Pipeline

```mermaid
flowchart TD
    classDef start fill:#0f62fe,stroke:#0043ce,stroke-width:2px,color:#ffffff
    classDef check fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f
    classDef proc fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef ocr fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef store fill:#e0f2fe,stroke:#0284c7,stroke-width:2px,color:#0c4a6e

    A(["User Drops or Selects Any File"]):::start --> B["Sanitize Filename & Validate Size Limit"]:::check
    B --> C["Save Original File to uploads/ for Visual Reader"]:::store
    C --> D{"Detect File Format"}:::check

    D -->|".pdf"| E["Extract Text per Page with pypdf"]:::proc
    E --> F{"Any Page Missing Text Layer?"}:::check
    F -->|"Yes (Scanned PDF)"| G["Render Page via PyMuPDF (fitz)<br/>Run Offline RapidOCR ONNX"]:::ocr
    F -->|"No"| H["Combine 1-Indexed Page Texts"]:::proc
    G --> H

    D -->|".png, .jpg, .webp, .bmp"| I["Enhance Contrast & Sharpness (Pillow)<br/>Run Offline RapidOCR ONNX"]:::ocr
    I --> H

    D -->|".docx / .pptx"| J["Extract Paragraphs, Tables,<br/>Slides & Speaker Notes"]:::proc
    J --> H

    D -->|".csv / .json / .md / .txt / code"| K["Decode & Structure Sections"]:::proc
    K --> H

    H --> L["Overlapping Semantic Chunker<br/>(Preserves Exact Page Numbers)"]:::proc
    L --> M["Generate 384-Dim Vector Embeddings"]:::ocr
    M --> N[("Insert Document + Chunks + Vectors<br/>into Neon PostgreSQL pgvector")]:::store
    N --> O(["Indexed & Ready for RAG, Search & Study Modes"]):::start
```
