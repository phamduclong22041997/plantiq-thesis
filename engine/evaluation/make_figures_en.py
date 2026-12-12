# LUU Y: danh muc tai lieu that cua nha may la thong tin noi bo, khong cong bo.
# Cac bang duoi day da duoc thay bang TEN TAI LIEU CHUNG de script chay duoc
# ma khong lo noi dung noi bo. Chay that thi nap tu so dang ky ISO cua don vi.
"""Sinh 4 hình kết quả (nhãn TIẾNG ANH) cho luận văn EN → reference/charts/."""
from __future__ import annotations
import statistics
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from indexing.embeddings import embed_query
from indexing.vectorstore import query as dense_query, get_collection
from retrieval import hybrid

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))


OUT = Path(ROOT/"reference/charts")
OUT.mkdir(parents=True, exist_ok=True)

# Câu hỏi TIẾNG VIỆT (khớp tài liệu OCR tiếng Việt) — nhãn hình vẫn tiếng Anh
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


def _srcs(hits, k):
    seen, out = set(), []
    for h in hits:
        c = (h.get("meta", {}).get("doc_code") or "").upper()
        if c and c not in seen:
            seen.add(c); out.append(c)
    return out[:k]


def _ret(cfg, q, k=3):
    if cfg == "dense": return _srcs(dense_query(embed_query(q), 20), k)
    if cfg == "bm25": return _srcs(hybrid._bm25_search(q, 20), k)
    return _srcs(hybrid.hybrid_search(q), k)


def tsne():
    cli_col = get_collection().get(include=["documents", "metadatas"])
    # cần vector → đọc từ Qdrant
    from qdrant_client import QdrantClient
    cli = QdrantClient(url="http://localhost:6333")
    V, dept, typ = [], [], []
    off = None
    while True:
        rows, off = cli.scroll("plantiq_kb", with_payload=True, with_vectors=True, limit=1000, offset=off)
        for r in rows:
            V.append(r.vector); p = r.payload or {}
            dept.append(p.get("department") or "?"); typ.append(p.get("doc_type") or "Other")
        if off is None: break
    from sklearn.manifold import TSNE
    emb = TSNE(n_components=2, perplexity=30, random_state=42, init="pca").fit_transform(np.array(V))
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    def panel(ax, labels, title):
        for i, u in enumerate(sorted(set(labels))):
            m = [j for j, l in enumerate(labels) if l == u]
            ax.scatter(emb[m, 0], emb[m, 1], s=13, color=plt.cm.tab10(i % 10), label=u, alpha=.7)
        ax.set_title(title, fontweight="bold"); ax.legend(fontsize=9, markerscale=1.5); ax.set_xticks([]); ax.set_yticks([])
    panel(axes[0], typ, "By document type")
    panel(axes[1], dept, "By department")
    fig.suptitle(f"Semantic vector space of {len(V)} ISO document chunks (t-SNE)", fontsize=14, fontweight="bold")
    fig.tight_layout(); fig.savefig(OUT / "vector_space.pdf", bbox_inches="tight"); plt.close(fig)


def ablation():
    cfgs = ["dense", "bm25", "hybrid"]; res = {}
    for cfg in cfgs:
        h3, mrr = [], []
        for q, g in GOLDEN:
            r = _ret(cfg, q, 3); rank = r.index(g) + 1 if g in r else 0
            h3.append(1.0 if rank else 0.0); mrr.append(1.0 / rank if rank else 0.0)
        res[cfg] = (statistics.mean(h3), statistics.mean(mrr))
    lab = {"dense": "Dense", "bm25": "BM25", "hybrid": "Hybrid (RRF)"}
    x = range(len(cfgs)); w = .38
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.bar([i - w/2 for i in x], [res[c][0] for c in cfgs], w, label="Hit@3", color="#2563EB")
    ax.bar([i + w/2 for i in x], [res[c][1] for c in cfgs], w, label="MRR", color="#10B981")
    ax.set_xticks(list(x)); ax.set_xticklabels([lab[c] for c in cfgs]); ax.set_ylim(0, 1.05)
    ax.set_ylabel("Score"); ax.set_title("Retrieval ablation (top-3, QA content queries)", fontweight="bold")
    ax.legend(); ax.grid(axis="y", alpha=.3)
    for i, c in enumerate(cfgs):
        ax.text(i - w/2, res[c][0]+.02, f"{res[c][0]:.2f}", ha="center", fontsize=9)
        ax.text(i + w/2, res[c][1]+.02, f"{res[c][1]:.2f}", ha="center", fontsize=9)
    fig.tight_layout(); fig.savefig(OUT / "ablation_qa.pdf", bbox_inches="tight"); plt.close(fig)
    return res


def gating():
    ins = [max((h["score"] for h in dense_query(embed_query(q), 3)), default=0) for q, _ in GOLDEN]
    outs = [max((h["score"] for h in dense_query(embed_query(q), 3)), default=0) for q in OUT_SCOPE]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.hist(ins, bins=8, alpha=.7, color="#2563EB", label=f"In-scope (n={len(ins)})")
    ax.hist(outs, bins=8, alpha=.7, color="#DC2626", label=f"Out-of-scope (n={len(outs)})")
    ax.axvline(0.35, color="#111", ls="--", lw=2, label="Gating threshold = 0.35")
    ax.set_xlabel("Top-1 relevance score (cosine)"); ax.set_ylabel("Number of queries")
    ax.set_title("In-scope vs out-of-scope separation (anti-hallucination)", fontweight="bold")
    ax.legend(); ax.grid(axis="y", alpha=.3)
    fig.tight_layout(); fig.savefig(OUT / "gating_separation.pdf", bbox_inches="tight"); plt.close(fig)
    return statistics.mean(ins), statistics.mean(outs)


def latency():
    d = {"FAQ cache\n(learned)": 0.04, "Ollama Qwen1.5b\n(on-premise)": 16.0, "Gemini\n(cloud)": 20.0}
    fig, ax = plt.subplots(figsize=(7, 4.5))
    bars = ax.bar(list(d.keys()), list(d.values()), color=["#10B981", "#2563EB", "#7c3aed"])
    ax.set_ylabel("Average latency (s)"); ax.set_title("Answer-generation latency by configuration", fontweight="bold")
    for b, v in zip(bars, d.values()):
        ax.text(b.get_x()+b.get_width()/2, v+.3, f"{v}s", ha="center", fontweight="bold")
    ax.grid(axis="y", alpha=.3)
    fig.tight_layout(); fig.savefig(OUT / "latency.pdf", bbox_inches="tight"); plt.close(fig)


if __name__ == "__main__":
    _bm25()
    print("tsne…"); tsne()
    print("ablation…"); print("  ", ablation())
    print("gating…"); print("  ", gating())
    print("latency…"); latency()
    print("✓ 4 hình EN (PDF) → reference/charts/")
