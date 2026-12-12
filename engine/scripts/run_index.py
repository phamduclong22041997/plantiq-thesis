"""Pipeline Indexing end-to-end: crawl -> load -> dedup -> tag -> chunk -> embed -> lưu.

Chạy:  python scripts/run_index.py --source data/sample [--no-tag]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tqdm import tqdm

from config import settings
from ingestion.chunking import chunk_text
from ingestion.crawler import crawl_folder
from ingestion.loader import load_text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="Thư mục dữ liệu cần index")
    ap.add_argument("--no-tag", action="store_true", help="Bỏ qua auto-tagging (nhanh hơn)")
    args = ap.parse_args()

    from indexing.embeddings import embed_texts
    from indexing.vectorstore import add_chunks, count
    from retrieval.hybrid import build_bm25

    records = crawl_folder(args.source)
    print(f"[1/5] Crawl: {len(records)} file hợp lệ")

    all_ids, all_docs, all_metas, bm25_corpus = [], [], [], []
    for rec in tqdm(records, desc="[2/5] Load+Chunk"):
        try:
            text = load_text(rec.path)
        except Exception as e:
            print(f"  ! Bỏ qua {rec.filename}: {e}")
            continue

        tags, title, summary = [], rec.filename, ""
        if not args.no_tag:
            try:
                from ingestion.tagging import auto_tag
                meta = auto_tag(text)
                tags, title, summary = meta["tags"], meta["title"] or rec.filename, meta["summary"]
            except Exception:
                pass

        for j, ch in enumerate(chunk_text(text)):
            all_ids.append(f"{rec.path}::{j}")
            all_docs.append(ch)
            all_metas.append({
                "source_path": rec.path, "filename": rec.filename,
                "department": rec.department, "title": title,
                "tags": ", ".join(tags), "summary": summary,
            })
            bm25_corpus.append({"text": ch, "meta": all_metas[-1]})

    print(f"[3/5] Tổng chunk: {len(all_docs)}")
    print("[4/5] Embedding (BGE-M3, CPU)...")
    embs = embed_texts(all_docs)

    print("[5/5] Lưu vào ChromaDB...")
    B = 256
    for i in range(0, len(all_ids), B):
        add_chunks(all_ids[i:i+B], embs[i:i+B], all_docs[i:i+B], all_metas[i:i+B])
    build_bm25(bm25_corpus)
    print(f"Hoàn tất. Tổng chunk trong KB: {count()}")


if __name__ == "__main__":
    main()
