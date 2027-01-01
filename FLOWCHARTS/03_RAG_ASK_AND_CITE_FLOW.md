# 03 — RAG "Ask & Cite" Query Pipeline

```mermaid
flowchart TD
    classDef start fill:#0f62fe,stroke:#0043ce,stroke-width:2px,color:#ffffff
    classDef decision fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f
    classDef rag fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef llm fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef ui fill:#e0f2fe,stroke:#0284c7,stroke-width:2px,color:#0c4a6e

    Q(["User Submits Question in Ask & Cite"]):::start --> G{"Is Greeting or Help Query?"}:::decision
    G -->|"Yes"| HI["Conversational Reply via Local Ollama<br/>(or Built-In Assistant Greeting)"]:::llm
    HI --> OUT

    G -->|"No"| V["Embed Question into 384D Vector"]:::rag
    V --> S[("Neon pgvector HNSW Search<br/>Cosine Similarity Top-K Chunks")]:::rag
    S --> M{"Relevant Text Chunks Found?"}:::decision

    M -->|"No / General Question"| GEN["Route Directly to Offline Ollama LLM<br/>(With OCR Tip if Scanned PDF)"]:::llm
    GEN --> OUT

    M -->|"Yes"| CTX["Build Grounded Prompt with<br/>[Source: Filename | Page X] Context"]:::rag
    CTX --> INF{"Available Inference Engine"}:::decision
    INF -->|"Ollama Online"| OLL["Generate Cited Answer<br/>(Auto-Detected Local Model)"]:::llm
    INF -->|"OpenAI Key Set"| OAI["Generate Cited Answer (OpenAI)"]:::llm
    INF -->|"100% Offline Fallback"| EXT["Extractive Sentence Synthesis<br/>with Exact [Page X] Citations"]:::llm

    OLL & OAI & EXT --> LOG["Log Query Latency & Citations to doc_query_logs"]:::rag
    LOG --> OUT(["Render Answer + Clickable Citation Cards"]):::ui
    OUT -->|"User Clicks [Page X]"| READ(["Open Visual Document Reader at Page X"]):::start
```
