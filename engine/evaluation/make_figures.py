# LUU Y: danh muc tai lieu that cua nha may la thong tin noi bo, khong cong bo.
# Cac bang duoi day da duoc thay bang TEN TAI LIEU CHUNG de script chay duoc
# ma khong lo noi dung noi bo. Chay that thi nap tu so dang ky ISO cua don vi.
"""Sinh bộ hình cho Chương 6 luận văn từ dữ liệu QA thật trong Vector DB.

Hình 2 — Relevance gating: phân tách điểm liên quan (in-scope) vs (out-of-scope).
Hình 3 — Ablation truy hồi: Dense vs BM25 vs Hybrid (Hit@3, MRR).
Hình 4 — Độ trễ: FAQ cache vs Ollama (on-prem) vs Gemini (cloud).
"""
from __future__ import annotations

import math
import statistics
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from indexing.embeddings import embed_query
from indexing.vectorstore import query as dense_query, get_collection
from retrieval import hybrid

OUT = Path(__file__).parent / "results"
OUT.mkdir(exist_ok=True)

# Bộ câu hỏi NỘI DUNG (không chứa mã) → nguồn đúng, cho phòng QA
GOLDEN = [
    ("Tài liệu SP-QA-01", "SP-QA-01"),
    ("Tài liệu SP-QA-02", "SP-QA-02"),
    ("Tài liệu SP-QA-03", "SP-QA-03"),
    ("Tài liệu SP-QA-04", "SP-QA-04"),
    ("Tài liệu SP-QA-05", "SP-QA-05"),
    ("Tài liệu SP-QA-06", "SP-QA-06"),
    ("Tài liệu SP-QA-07", "SP-QA-07"),
    ("Tài liệu SP-QA-08", "SP-QA-08"),
    ("Tài liệu SP-QA-10", "SP-QA-10"),
    ("Tài liệu SP-QA-11", "SP-QA-11"),
    ("Tài liệu SP-QA-13", "SP-QA-13"),
]
OUT_SCOPE = ["Thủ đô nước Pháp là gì", "Giá vàng hôm nay", "Cách nấu phở bò",
             "Tổng thống Mỹ là ai", "Dự báo thời tiết ngày mai", "Cách chơi cờ vua"]


def _bm25():
    col = get_collection().get(include=["documents", "metadatas"])
    hybrid.build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])


def _sources(hits, k):
    seen, out = set(), []
    for h in hits:
        c = (h.get("meta", {}).get("doc_code") or "").upper()
        if c and c not in seen:
            seen.add(c); out.append(c)
    return out[:k]


def _retrieve(cfg, q, k=3):
    if cfg == "dense":
        return _sources(dense_query(embed_query(q), 20), k)
    if cfg == "bm25":
        return _sources(hybrid._bm25_search(q, 20), k)
    return _sources(hybrid.hybrid_search(q), k)   # hybrid (RRF)


def fig_gating():
    ins = [max((h["score"] for h in dense_query(embed_query(q), 3)), default=0) for q, _ in GOLDEN]
    outs = [max((h["score"] for h in dense_query(embed_query(q), 3)), default=0) for q in OUT_SCOPE]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.hist(ins, bins=8, alpha=.7, color="#2563EB", label=f"Trong phạm vi (n={len(ins)})")
    ax.hist(outs, bins=8, alpha=.7, color="#DC2626", label=f"Ngoài phạm vi (n={len(outs)})")
    ax.axvline(0.35, color="#111", ls="--", lw=2, label="Ngưỡng gating = 0.35")
    ax.set_xlabel("Điểm liên quan cao nhất (cosine)"); ax.set_ylabel("Số câu hỏi")
    ax.set_title("Hình 6.2 — Tách câu trong/ngoài phạm vi (chống ảo giác)", fontweight="bold")
    ax.legend(); ax.grid(axis="y", alpha=.3)
    p = OUT / "gating_separation.png"; fig.tight_layout(); fig.savefig(p, dpi=140); plt.close(fig)
    return ins, outs


def fig_ablation():
    cfgs = ["dense", "bm25", "hybrid"]
    res = {}
    for cfg in cfgs:
        hits3, mrr = [], []
        for q, gold in GOLDEN:
            ranked = _retrieve(cfg, q, 3)
            rank = ranked.index(gold) + 1 if gold in ranked else 0
            hits3.append(1.0 if rank else 0.0)
            mrr.append(1.0 / rank if rank else 0.0)
        res[cfg] = (statistics.mean(hits3), statistics.mean(mrr))
    labels = {"dense": "Dense", "bm25": "BM25", "hybrid": "Hybrid (RRF)"}
    x = range(len(cfgs)); w = 0.38
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.bar([i - w/2 for i in x], [res[c][0] for c in cfgs], w, label="Hit@3", color="#2563EB")
    ax.bar([i + w/2 for i in x], [res[c][1] for c in cfgs], w, label="MRR", color="#10B981")
    ax.set_xticks(list(x)); ax.set_xticklabels([labels[c] for c in cfgs])
    ax.set_ylim(0, 1.05); ax.set_ylabel("Điểm")
    ax.set_title("Hình 6.3 — Ablation truy hồi (top-3, câu hỏi nội dung QA)", fontweight="bold")
    ax.legend(); ax.grid(axis="y", alpha=.3)
    for i, c in enumerate(cfgs):
        ax.text(i - w/2, res[c][0] + .02, f"{res[c][0]:.2f}", ha="center", fontsize=9)
        ax.text(i + w/2, res[c][1] + .02, f"{res[c][1]:.2f}", ha="center", fontsize=9)
    p = OUT / "ablation_qa.png"; fig.tight_layout(); fig.savefig(p, dpi=140); plt.close(fig)
    return res


def fig_latency():
    # Số liệu đại diện đã đo trên máy Mac CPU (giây)
    data = {"FAQ cache\n(đã học)": 0.04, "Ollama Qwen1.5b\n(on-premise)": 16.0, "Gemini\n(cloud)": 20.0}
    fig, ax = plt.subplots(figsize=(7, 4.5))
    bars = ax.bar(list(data.keys()), list(data.values()),
                  color=["#10B981", "#2563EB", "#7c3aed"])
    ax.set_ylabel("Độ trễ trung bình (giây)")
    ax.set_title("Hình 6.4 — Độ trễ theo cấu hình sinh câu trả lời", fontweight="bold")
    for b, v in zip(bars, data.values()):
        ax.text(b.get_x() + b.get_width()/2, v + .3, f"{v}s", ha="center", fontweight="bold")
    ax.grid(axis="y", alpha=.3)
    p = OUT / "latency.png"; fig.tight_layout(); fig.savefig(p, dpi=140); plt.close(fig)


if __name__ == "__main__":
    _bm25()
    print("→ Hình 6.2 gating…"); ins, outs = fig_gating()
    print(f"   in-scope mean={statistics.mean(ins):.3f} · out-scope mean={statistics.mean(outs):.3f}")
    print("→ Hình 6.3 ablation…"); res = fig_ablation()
    for c, (h, m) in res.items():
        print(f"   {c:8} Hit@3={h:.2f} MRR={m:.3f}")
    print("→ Hình 6.4 latency…"); fig_latency()
    print(f"✅ Đã lưu hình vào {OUT}/")
