"""Vòng phản hồi (learning loop) — 'càng dùng càng thông minh'.

Lưu phản hồi 👍/👎 của người dùng vào feedback.jsonl kèm embedding câu hỏi, rồi:
  - Cấp 1 (FAQ cache): câu hỏi rất giống câu đã 👍 → trả đáp án đã duyệt ngay.
  - Cấp 2 (boost): mã tài liệu được 👍 cho câu tương tự → ưu tiên khi truy hồi.
  - Cấp 3 (fine-tune): xuất cặp (câu hỏi, chunk đúng) để huấn luyện lại reranker.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from config import settings

FB_FILE = Path(settings.persist_dir).parent / "feedback.jsonl"
_cache: list | None = None


def _np():
    import numpy as np
    return np


def _load() -> list:
    global _cache
    if _cache is not None:
        return _cache
    _cache = []
    if FB_FILE.exists():
        np = _np()
        for line in FB_FILE.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(line)
                d["_v"] = np.array(d["q_emb"], dtype="float32") if d.get("q_emb") else None
                _cache.append(d)
            except Exception:
                pass
    return _cache


def _sim(a, b) -> float:
    np = _np()
    return float(a @ b / ((np.linalg.norm(a) * np.linalg.norm(b)) + 1e-9))


def record(question: str, rating: str, good_source: str = "", answer: str = "",
           q_emb: list | None = None):
    """Ghi 1 phản hồi. rating = 'up' | 'down'. good_source = doc_code/nguồn đúng (nếu có)."""
    d = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "question": question, "rating": rating,
         "good_source": good_source, "answer": (answer or "")[:600], "q_emb": q_emb}
    FB_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(FB_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")
    c = _load()
    d2 = dict(d)
    d2["_v"] = _np().array(q_emb, dtype="float32") if q_emb else None
    c.append(d2)


def faq_lookup(q_emb: list, threshold: float | None = None) -> dict | None:
    """Cấp 1: câu hỏi rất giống một câu đã 👍 → trả bản ghi đó (đáp án đã duyệt)."""
    threshold = threshold if threshold is not None else 0.94
    np = _np()
    q = np.array(q_emb, dtype="float32")
    best, bs = None, 0.0
    for d in _load():
        if d.get("rating") == "up" and d.get("_v") is not None and d.get("answer"):
            s = _sim(q, d["_v"])
            if s > bs:
                bs, best = s, d
    return best if best and bs >= threshold else None


def boosted_codes(q_emb: list, threshold: float = 0.82) -> set:
    """Cấp 2: mã tài liệu được 👍 cho câu hỏi tương tự → tập mã cần ưu tiên."""
    np = _np()
    q = np.array(q_emb, dtype="float32")
    codes = set()
    for d in _load():
        if d.get("rating") == "up" and d.get("good_source") and d.get("_v") is not None:
            if _sim(q, d["_v"]) >= threshold:
                codes.add(str(d["good_source"]).upper())
    return codes


def stats() -> dict:
    c = _load()
    up = sum(1 for d in c if d.get("rating") == "up")
    down = sum(1 for d in c if d.get("rating") == "down")
    return {"total": len(c), "up": up, "down": down,
            "with_source": sum(1 for d in c if d.get("good_source"))}


def export_training_pairs() -> list:
    """Cấp 3: xuất cặp (query, positive) từ các phản hồi 👍 có nguồn đúng — để fine-tune reranker."""
    return [{"query": d["question"], "positive": d["good_source"]}
            for d in _load() if d.get("rating") == "up" and d.get("good_source")]
