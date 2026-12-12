"""Nạp corpus mẫu (evaluation/corpus.json) vào kho tri thức — reset trước khi nạp.
Chạy:  PYTHONPATH=. python evaluation/seed.py
"""
from __future__ import annotations

import json
from pathlib import Path

from ingestion.chunking import chunk_text
from indexing.embeddings import embed_texts
from indexing.vectorstore import add_chunks, get_collection
from retrieval.hybrid import build_bm25

HERE = Path(__file__).parent


def reset():
    col = get_collection()
    existing = col.get()
    if existing["ids"]:
        col.delete(ids=existing["ids"])
    print(f"[seed] Đã xóa {len(existing['ids'])} chunk cũ")


def seed():
    reset()
    corpus = json.loads((HERE / "corpus.json").read_text(encoding="utf-8"))
    total = 0
    for doc in corpus:
        chunks = chunk_text(doc["text"])
        ids = [f"eval::{doc['title']}::{i}" for i in range(len(chunks))]
        metas = [{"source_path": doc["title"], "title": doc["title"],
                  "department": doc.get("department", "")} for _ in chunks]
        add_chunks(ids, embed_texts(chunks), chunks, metas)
        total += len(chunks)
        print(f"[seed] + {doc['title']} ({doc.get('department','')}) — {len(chunks)} chunk")

    col = get_collection().get(include=["documents", "metadatas"])
    build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])
    print(f"[seed] Hoàn tất: {total} chunk từ {len(corpus)} tài liệu.")


if __name__ == "__main__":
    seed()
