"""Phát hiện trùng lặp & phiên bản tài liệu.

- Trùng tuyệt đối: so khớp hash nội dung.
- Trùng gần đúng / phiên bản: cosine similarity giữa embedding tài liệu.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass
class DupResult:
    path_a: str
    path_b: str
    similarity: float
    kind: str   # "exact" | "near"


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def find_duplicates(docs: list[dict], embeddings=None, threshold: float | None = None) -> list[DupResult]:
    """docs: [{path, text, embedding?}]. Trả về các cặp trùng/phiên bản.

    Nếu chưa có embedding, chỉ phát hiện trùng tuyệt đối theo hash.
    """
    from config import settings
    threshold = threshold or settings.dedup_similarity
    results: list[DupResult] = []

    # 1) Exact theo hash
    seen: dict[str, str] = {}
    for d in docs:
        h = content_hash(d["text"])
        if h in seen:
            results.append(DupResult(seen[h], d["path"], 1.0, "exact"))
        else:
            seen[h] = d["path"]

    # 2) Near-duplicate theo cosine similarity (nếu có embedding)
    embs = [d.get("embedding") for d in docs]
    if all(e is not None for e in embs) and len(docs) > 1:
        import numpy as np
        M = np.array(embs, dtype="float32")
        M /= (np.linalg.norm(M, axis=1, keepdims=True) + 1e-9)
        sim = M @ M.T
        for i in range(len(docs)):
            for j in range(i + 1, len(docs)):
                s = float(sim[i, j])
                if s >= threshold and s < 1.0:
                    results.append(DupResult(docs[i]["path"], docs[j]["path"], s, "near"))
    return results
