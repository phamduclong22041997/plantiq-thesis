"""Mô hình embedding — chọn backend theo cấu hình.

- backend "bge"  : BGE-M3 (FlagEmbedding) — bản chuẩn cho server (nặng, chất lượng cao).
- backend "light": sentence-transformers model nhỏ đa ngôn ngữ — cho test logic trên Mac (nhẹ).
"""
from __future__ import annotations

from functools import lru_cache

from config import settings


@lru_cache(maxsize=1)
def _bge():
    """BGE-M3 qua sentence-transformers (pooling CLS đúng như model card).

    Trước đây dùng FlagEmbedding, nhưng (a) thư viện đó không được cài trong môi
    trường triển khai, và (b) dùng CHUNG một thư viện cho cả tài liệu và câu truy vấn
    là điều kiện bắt buộc để vector so sánh được với nhau. Index `plantiq_kb_bgem3`
    được tạo bằng đúng đường dẫn mã hoá này.
    """
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(settings.embed_model, device=settings.embed_device)
    m.max_seq_length = settings.embed_max_length
    return m


@lru_cache(maxsize=1)
def _light():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(settings.embed_model_light, device=settings.embed_device)


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Trả về danh sách vector dense (backend theo settings.embed_backend)."""
    if not texts:
        return []
    if settings.embed_backend == "light":
        vecs = _light().encode(texts, batch_size=16, normalize_embeddings=True)
        return [v.tolist() for v in vecs]
    vecs = _bge().encode(texts, batch_size=8, normalize_embeddings=True)
    return [v.tolist() for v in vecs]


def embed_query(text: str) -> list[float]:
    return embed_texts([text])[0]
