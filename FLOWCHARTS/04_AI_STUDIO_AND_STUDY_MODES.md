# 04 — AI Studio, Study Modes & 8 Export Formats

```mermaid
flowchart LR
    classDef src fill:#0f62fe,stroke:#0043ce,stroke-width:2px,color:#ffffff
    classDef study fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef studio fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef exp fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f

    DB[("Indexed Document Chunks<br/>Neon pgvector")]:::src

    subgraph STUDY["Interactive Study Modes"]
        FC["Flashcards<br/>3D Flip Cards + Page Citations"]:::study
        QZ["Quiz Mode<br/>MCQs + Instant Score + Explanations"]:::study
        MM["Mermaid.js Mind-Maps<br/>Live Visual Hierarchy"]:::study
    end

    subgraph STUDIO["Enterprise AI Studio"]
        KG["Knowledge Graph<br/>Entities & Co-Occurrence Edges"]:::studio
        TUT["Socratic AI Tutor<br/>Hints + Answer Grading + Mastery"]:::studio
        RES["Multi-Doc Research<br/>Cross-Document Synthesis"]:::studio
        LP["Learning Path Generator<br/>Milestones + Time Estimates"]:::studio
        VIS["Explain with Visuals<br/>Auto Mermaid Flowcharts"]:::studio
        WS["Semantic Workspaces<br/>Cosine Embedding Clustering"]:::studio
    end

    subgraph EXPORTS["8 Supported Export Formats"]
        E1["PDF (.pdf)"]:::exp
        E2["Word (.docx)"]:::exp
        E3["Markdown (.md)"]:::exp
        E4["CSV (.csv) & JSON (.json)"]:::exp
        E5["SVG, PNG & Mermaid Code"]:::exp
    end

    DB --> FC & QZ & MM
    DB --> KG & TUT & RES & LP & VIS & WS
    FC & QZ --> E1 & E2 & E3 & E4
    MM --> E1 & E3 & E5
```
