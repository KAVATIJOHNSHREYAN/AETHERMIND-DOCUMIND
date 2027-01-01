# 05 — Security, Authentication & Render Deployment

```mermaid
flowchart TD
    classDef sec fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#7f1d1d
    classDef auth fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef dev fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef cloud fill:#0f62fe,stroke:#0043ce,stroke-width:2px,color:#ffffff

    subgraph SEC["Enterprise Security & Multi-Tenant Auth"]
        REQ["Incoming HTTP Request"]:::auth --> RL["Sliding-Window Rate Limiter<br/>+ Security Headers"]:::sec
        RL --> JWT["Verify JWT HttpOnly Cookie<br/>(PBKDF2-SHA256 Password Hashing)"]:::auth
        JWT --> ISO["Tenant-Isolated Queries<br/>(WHERE user_id = current_user.id)"]:::sec
        ISO --> AUD["Write Event to doc_audit_logs"]:::auth
    end

    subgraph DEPLOY["CI/CD & Cloud Deployment"]
        DEV["Local Workspace<br/>Python + FastAPI + Git"]:::dev --> GH["GitHub Repository<br/>KAVATIJOHNSHREYAN/AETHERMIND-DOCUMIND"]:::auth
        GH -->|"Auto-Deploy on Push"| RN["Render Web Service<br/>render.yaml + requirements-render.txt"]:::cloud
        RN <-->|"SSL Pooled Connection"| NEON[("Neon Serverless PostgreSQL<br/>pgvector Extension Enabled")]:::dev
    end
```
