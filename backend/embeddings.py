from __future__ import annotations

import hashlib
import logging
import math
import re
from typing import Sequence

import numpy as np

from backend.config import settings

logger = logging.getLogger(__name__)

_model = None
_model_failed = False


def _load_sentence_transformer():
    global _model, _model_failed
    if _model is not None or _model_failed:
        return _model
    try:
        from sentence_transformers import SentenceTransformer

        logger.info("Loading local embedding model: %s", settings.embedding_model)
        _model = SentenceTransformer(settings.embedding_model)
        return _model
    except Exception as exc:
        logger.warning(
            "SentenceTransformer unavailable (%s). Using deterministic offline hash embeddings.",
            exc,
        )
        _model_failed = True
        return None


def _hash_embed(text: str, dim: int) -> list[float]:
    """Deterministic, 100% offline n-gram feature-hashing embedding fallback."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    if not tokens:
        vec[0] = 1.0
        return vec.tolist()

    # Unigrams + bigrams for better semantic overlap
    features = list(tokens) + [
        f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)
    ]
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "little")
        idx = h % dim
        sign = 1.0 if ((h >> 16) & 1) == 0 else -1.0
        vec[idx] += sign

    norm = float(np.linalg.norm(vec))
    if norm > 0 and not math.isnan(norm):
        vec /= norm
    return vec.tolist()


def embed_texts(texts: Sequence[str]) -> list[list[float]]:
    """Generate L2-normalized dense vector embeddings for a batch of texts."""
    if not texts:
        return []

    model = _load_sentence_transformer()
    if model is not None:
        vectors = model.encode(
            list(texts),
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [v.astype(np.float32).tolist() for v in vectors]

    return [_hash_embed(t, settings.embedding_dim) for t in texts]


def embed_query(query: str) -> list[float]:
    return embed_texts([query])[0]


def embedding_backend_name() -> str:
    model = _load_sentence_transformer()
    if model is not None:
        return f"sentence-transformers ({settings.embedding_model})"
    return f"offline-hash-embeddings (dim={settings.embedding_dim})"
