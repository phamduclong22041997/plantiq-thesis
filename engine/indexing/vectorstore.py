"""ChromaDB client + Knowledge Base (lưu metadata/tags/summary/source path).

Không di chuyển file gốc — mỗi chunk lưu kèm source_path để truy vết.
"""
from __future__ import annotations

from functools import lru_cache

from config import settings


@lru_cache(maxsize=1)
def _client():
    import chromadb
    # Persistent local (đơn giản, on-prem). Có thể đổi sang HttpClient khi chạy container.
    return chromadb.PersistentClient(path=settings.persist_dir)


def get_collection():
    """Trả collection theo backend cấu hình (chroma | qdrant) — cùng interface."""
    if settings.vector_backend == "qdrant":
        from indexing.qdrant_store import get_qdrant_collection
        return get_qdrant_collection()
    return _client().get_or_create_collection(
        name=settings.chroma_collection,
        metadata={"hnsw:space": "cosine"},
    )


def add_chunks(ids, embeddings, documents, metadatas):
    """Thêm chunk vào collection. metadatas nên chứa: source_path, department, tags, title."""
    get_collection().add(
        ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas,
    )


def query(embedding, top_k: int, where: dict | None = None):
    """Truy vấn dense. `where` để lọc metadata (vd theo phòng ban/quyền)."""
    res = get_collection().query(
        query_embeddings=[embedding], n_results=top_k, where=where,
        include=["documents", "metadatas", "distances"],
    )
    hits = []
    for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
        hits.append({"text": doc, "meta": meta, "score": 1.0 - dist})
    return hits


def count() -> int:
    return get_collection().count()


def list_documents() -> list[dict]:
    """Gom các chunk theo tài liệu (source_path) → danh sách tài liệu cho trang quản lý."""
    col = get_collection().get(include=["metadatas"])
    docs: dict[str, dict] = {}
    for meta in col.get("metadatas", []) or []:
        key = meta.get("source_path") or meta.get("title") or "?"
        d = docs.setdefault(key, {"title": meta.get("title") or key, "source_path": key,
                                   "department": meta.get("department") or "", "chunks": 0})
        d["chunks"] += 1
    return sorted(docs.values(), key=lambda x: x["title"].lower())


def delete_document(source_path: str) -> int:
    """Xóa toàn bộ chunk của 1 tài liệu theo source_path. Trả về số chunk còn lại."""
    col = get_collection()
    col.delete(where={"source_path": source_path})
    return col.count()
