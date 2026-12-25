from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from backend.config import settings

logger = logging.getLogger(__name__)

_pool: ConnectionPool | None = None


def _configure_conn(conn: psycopg.Connection) -> None:
    try:
        register_vector(conn)
    except Exception:
        # Extension may not be created yet on the very first connection
        pass


def get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        if not settings.database_url:
            raise RuntimeError("DATABASE_URL is not configured in .env")
        _pool = ConnectionPool(
            conninfo=settings.database_url,
            min_size=1,
            max_size=8,
            kwargs={"row_factory": dict_row},
            configure=_configure_conn,
            open=True,
        )
    return _pool


@contextmanager
def get_conn() -> Iterator[psycopg.Connection]:
    pool = get_pool()
    with pool.connection() as conn:
        yield conn


def init_db() -> None:
    """Create pgvector extension, tables, and vector index if they do not exist."""
    dim = settings.embedding_dim
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            conn.commit()

        register_vector(conn)

        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id SERIAL PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    summary TEXT DEFAULT '',
                    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS document_chunks (
                    id SERIAL PRIMARY KEY,
                    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    page_number INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding vector({dim}) NOT NULL
                );
                """
            )
            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_document_chunks_doc_id
                ON document_chunks (document_id);
                """
            )
            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_document_chunks_embedding_hnsw
                ON document_chunks
                USING hnsw (embedding vector_cosine_ops);
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS study_artifacts (
                    id SERIAL PRIMARY KEY,
                    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    artifact_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content_json JSONB NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            conn.commit()
    logger.info("Database schema initialized with pgvector (dim=%d).", dim)


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def insert_document(
    filename: str,
    file_type: str,
    page_count: int,
    summary: str,
    chunks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Insert a document and all its embedded chunks atomically."""
    with get_conn() as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO documents (filename, file_type, page_count, chunk_count, summary)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, filename, file_type, page_count, chunk_count, summary, uploaded_at;
                """,
                (filename, file_type, page_count, len(chunks), summary),
            )
            doc = cur.fetchone()
            doc_id = doc["id"]

            if chunks:
                cur.executemany(
                    """
                    INSERT INTO document_chunks (document_id, page_number, chunk_index, content, embedding)
                    VALUES (%s, %s, %s, %s, %s);
                    """,
                    [
                        (
                            doc_id,
                            c["page_number"],
                            c["chunk_index"],
                            c["content"],
                            c["embedding"],
                        )
                        for c in chunks
                    ],
                )
            conn.commit()
            return dict(doc)


def list_documents() -> list[dict[str, Any]]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, filename, file_type, page_count, chunk_count, summary, uploaded_at
                FROM documents
                ORDER BY uploaded_at DESC;
                """
            )
            return [dict(r) for r in cur.fetchall()]


def get_document(document_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, filename, file_type, page_count, chunk_count, summary, uploaded_at
                FROM documents
                WHERE id = %s;
                """,
                (document_id,),
            )
            row = cur.fetchone()
            return dict(row) if row else None


def delete_document(document_id: int) -> bool:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM documents WHERE id = %s RETURNING id;", (document_id,))
            deleted = cur.fetchone()
            conn.commit()
            return deleted is not None


def get_document_chunks(document_id: int, limit: int = 80) -> list[dict[str, Any]]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, document_id, page_number, chunk_index, content
                FROM document_chunks
                WHERE document_id = %s
                ORDER BY page_number ASC, chunk_index ASC
                LIMIT %s;
                """,
                (document_id, limit),
            )
            return [dict(r) for r in cur.fetchall()]


def search_similar_chunks(
    query_embedding: list[float],
    document_id: int | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Cosine similarity search using pgvector <=> operator."""
    with get_conn() as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            if document_id is not None:
                cur.execute(
                    """
                    SELECT
                        c.id,
                        c.document_id,
                        d.filename,
                        c.page_number,
                        c.chunk_index,
                        c.content,
                        1 - (c.embedding <=> %s::vector) AS similarity
                    FROM document_chunks c
                    JOIN documents d ON d.id = c.document_id
                    WHERE c.document_id = %s
                    ORDER BY c.embedding <=> %s::vector
                    LIMIT %s;
                    """,
                    (query_embedding, document_id, query_embedding, top_k),
                )
            else:
                cur.execute(
                    """
                    SELECT
                        c.id,
                        c.document_id,
                        d.filename,
                        c.page_number,
                        c.chunk_index,
                        c.content,
                        1 - (c.embedding <=> %s::vector) AS similarity
                    FROM document_chunks c
                    JOIN documents d ON d.id = c.document_id
                    ORDER BY c.embedding <=> %s::vector
                    LIMIT %s;
                    """,
                    (query_embedding, query_embedding, top_k),
                )
            return [dict(r) for r in cur.fetchall()]


def save_study_artifact(
    document_id: int,
    artifact_type: str,
    title: str,
    content_json: Any,
) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO study_artifacts (document_id, artifact_type, title, content_json)
                VALUES (%s, %s, %s, %s::jsonb)
                RETURNING id, document_id, artifact_type, title, content_json, created_at;
                """,
                (document_id, artifact_type, title, json.dumps(content_json)),
            )
            row = cur.fetchone()
            conn.commit()
            return dict(row)


def list_study_artifacts(document_id: int | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            if document_id is not None:
                cur.execute(
                    """
                    SELECT id, document_id, artifact_type, title, content_json, created_at
                    FROM study_artifacts
                    WHERE document_id = %s
                    ORDER BY created_at DESC;
                    """,
                    (document_id,),
                )
            else:
                cur.execute(
                    """
                    SELECT id, document_id, artifact_type, title, content_json, created_at
                    FROM study_artifacts
                    ORDER BY created_at DESC
                    LIMIT 30;
                    """
                )
            return [dict(r) for r in cur.fetchall()]
