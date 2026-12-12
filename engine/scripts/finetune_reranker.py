"""Cấp 3 — Fine-tune lại cross-encoder reranker từ phản hồi người dùng.

Ý tưởng: mỗi phản hồi 👍 cho ta cặp (câu hỏi → tài liệu ĐÚNG). Ta lấy đoạn văn của
tài liệu đúng làm mẫu DƯƠNG, các đoạn truy hồi khác làm mẫu ÂM (hard negatives),
rồi huấn luyện CrossEncoder để chấm (câu hỏi, đoạn đúng) cao hơn.

Càng nhiều phản hồi → reranker càng khớp nghiệp vụ nhà máy → "càng dùng càng thông minh".

Chạy (nên có GPU; CPU vẫn được nhưng chậm):
    PYTHONPATH=. python scripts/finetune_reranker.py --epochs 1 --out models/reranker-plantiq

Cần đủ dữ liệu: khuyến nghị >= 50 phản hồi 👍 có nguồn. Ít hơn chỉ để chạy thử pipeline.
"""
from __future__ import annotations

import argparse
import random

from serving import feedback
from retrieval.hybrid import hybrid_search, build_bm25
from indexing.vectorstore import get_collection


def _bootstrap_bm25():
    col = get_collection().get(include=["documents", "metadatas"])
    if col["ids"]:
        build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])


def _chunk_text_of(doc_code: str) -> str | None:
    col = get_collection().get(include=["documents", "metadatas"])
    for doc, meta in zip(col["documents"], col["metadatas"]):
        if (meta.get("doc_code") or "").upper() == doc_code.upper():
            return doc
    return None


def build_samples() -> list:
    """Trả về list InputExample(texts=[query, passage], label=1.0/0.0)."""
    from sentence_transformers import InputExample
    _bootstrap_bm25()
    pairs = feedback.export_training_pairs()
    print(f"[finetune] {len(pairs)} cặp (query, nguồn đúng) từ phản hồi 👍")
    samples = []
    for p in pairs:
        q, code = p["query"], p["positive"]
        pos = _chunk_text_of(code)
        if not pos:
            continue
        samples.append(InputExample(texts=[q, pos], label=1.0))
        # hard negatives: các đoạn truy hồi cho câu hỏi nhưng KHÁC nguồn đúng
        negs = [c["text"] for c in hybrid_search(q)
                if (c.get("meta", {}).get("doc_code") or "").upper() != code.upper()][:3]
        for n in negs:
            samples.append(InputExample(texts=[q, n], label=0.0))
    return samples


def main(a):
    from sentence_transformers import CrossEncoder
    from torch.utils.data import DataLoader

    samples = build_samples()
    if len(samples) < 8:
        print(f"[finetune] Chưa đủ dữ liệu ({len(samples)} mẫu). Cần thêm phản hồi 👍 rồi chạy lại.")
        return
    random.shuffle(samples)
    print(f"[finetune] Huấn luyện trên {len(samples)} mẫu, {a.epochs} epoch → {a.out}")
    model = CrossEncoder(a.base, num_labels=1)
    loader = DataLoader(samples, shuffle=True, batch_size=a.batch)
    model.fit(train_dataloader=loader, epochs=a.epochs, warmup_steps=max(1, len(loader) // 10),
              output_path=a.out)
    print(f"[finetune] ✅ Đã lưu model tại {a.out}. Đặt RERANKER_MODEL={a.out} để dùng.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="cross-encoder/ms-marco-MiniLM-L-6-v2",
                    help="model gốc để fine-tune (nhẹ, đa ngữ nên dùng bge-reranker khi có GPU)")
    ap.add_argument("--out", default="models/reranker-plantiq")
    ap.add_argument("--epochs", type=int, default=1)
    ap.add_argument("--batch", type=int, default=8)
    main(ap.parse_args())
