"""Truy hồi lai: Dense (ChromaDB) + Lexical (BM25), hợp nhất bằng RRF.

Mạnh cho mã máy/mã lỗi/thông số (E-201, PLC S7-1200) nhờ nhánh BM25.
"""
from __future__ import annotations

from config import settings

# BM25 index nạp trong bộ nhớ (cho tập mẫu). Production: lưu/nạp từ đĩa.
_bm25 = None
_bm25_corpus: list[dict] = []


def build_bm25(corpus: list[dict]):
    """corpus: [{text, meta}]. Xây BM25 index từ toàn bộ chunk."""
    global _bm25, _bm25_corpus
    from rank_bm25 import BM25Okapi
    _bm25_corpus = [c for c in corpus if c.get("text")]   # bỏ chunk rỗng/None
    tokenized = [c["text"].lower().split() for c in _bm25_corpus]
    _bm25 = BM25Okapi(tokenized) if tokenized else None


def _bm25_search(query: str, top_k: int, allowed: set | None = None,
                 doc_types: list | None = None) -> list[dict]:
    if _bm25 is None:
        return []
    scores = _bm25.get_scores(query.lower().split())
    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    dtset = set(doc_types) if doc_types else None
    out = []
    for i in order:
        meta = _bm25_corpus[i].get("meta", {})
        if allowed is not None and (meta.get("department") or "") not in allowed:
            continue  # RBAC: bỏ chunk ngoài phòng ban được phép
        if dtset is not None and (meta.get("doc_type") or "") not in dtset:
            continue  # lọc theo loại tài liệu
        out.append({**_bm25_corpus[i], "score": float(scores[i])})
        if len(out) >= top_k:
            break
    return out


def _rrf(rank_lists: list[list[dict]], k: int) -> list[dict]:
    """Reciprocal Rank Fusion: hợp nhất nhiều danh sách xếp hạng."""
    fused: dict[str, dict] = {}
    for rank_list in rank_lists:
        for rank, item in enumerate(rank_list):
            text = item.get("text") or ""
            if not text:
                continue                      # bỏ chunk rỗng/None (an toàn khi ghi đồng thời)
            key = text[:200]
            fused.setdefault(key, {"item": item, "score": 0.0})
            fused[key]["score"] += 1.0 / (k + rank + 1)
    out = sorted(fused.values(), key=lambda x: x["score"], reverse=True)
    return [{**o["item"], "rrf": o["score"]} for o in out]


def hybrid_search(query: str, departments: list[str] | None = None,
                  doc_types: list[str] | None = None) -> list[dict]:
    """Trả về danh sách ứng viên đã hợp nhất (chưa rerank).

    departments=None → xem tất cả (admin); ngược lại lọc RBAC theo phòng ban.
    doc_types → chỉ tìm trong các loại tài liệu chỉ định (SP/WI/GMP/Form/Manual…).
    """
    from indexing.embeddings import embed_query
    from indexing.vectorstore import query as dense_query

    allowed = None
    clauses = []
    if departments is not None:
        allowed = set(departments) | {"", "ALL"}
        conds = [{"department": d} for d in allowed]
        clauses.append(conds[0] if len(conds) == 1 else {"$or": conds})
    if doc_types:
        clauses.append({"doc_type": {"$in": list(doc_types)}})
    where = None if not clauses else (clauses[0] if len(clauses) == 1 else {"$and": clauses})

    dense_hits = dense_query(embed_query(query), settings.top_k_dense, where=where)
    bm25_hits = _bm25_search(query, settings.top_k_bm25, allowed=allowed, doc_types=doc_types)
    return _rrf([dense_hits, bm25_hits], settings.rrf_k)
