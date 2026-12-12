"""RQ2 — Tác động của cross-encoder reranker, CHẠY THẬT.
So sánh: RRF (hybrid, không rerank) vs RRF + BGE-reranker-v2-m3 trên cùng bộ vàng 132 câu.
Reranker chấm lại TOP-N ứng viên hợp nhất rồi lấy top-3.
Xuất: reference/charts/rerank_impact.pdf + /tmp/rq2.json
"""
from __future__ import annotations
import json, re, statistics, time
from pathlib import Path
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

from indexing.vectorstore import get_collection
from retrieval import hybrid

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))


OUT = Path(ROOT/"reference/charts"); OUT.mkdir(parents=True, exist_ok=True)
RERANKER = "BAAI/bge-reranker-v2-m3"
CAND = 10          # số ứng viên đưa vào reranker (cân bằng CPU)


def clean_title(fn: str) -> str:
    s = fn.rsplit(".", 1)[0]
    s = re.sub(r"^[A-Z]{2,5}(?:-[A-Z0-9]+){1,4}\s*", "", s)
    s = re.sub(r"[._\s-]*(Rev|R|v|ver)[._\s-]*\d+.*$", "", s, flags=re.I)
    s = re.sub(r"_R\d+.*$", "", s)
    return re.sub(r"[_]+", " ", s).strip() or fn


def golden():
    docs = json.load(open("/tmp/doc_codes.json", encoding="utf-8"))
    return [(clean_title(d["fn"]), d["code"].upper()) for d in docs if len(clean_title(d["fn"])) >= 6]


def _bm25():
    col = get_collection().get(include=["documents", "metadatas"])
    hybrid.build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])


def codes_of(hits, k):
    seen, out = set(), []
    for h in hits:
        c = (h.get("meta", {}).get("doc_code") or "").upper()
        if c and c not in seen:
            seen.add(c); out.append(c)
            if len(out) >= k:
                break
    return out


def metrics(ranks, n):
    h1 = sum(1 for r in ranks if r == 1) / n
    h3 = sum(1 for r in ranks if 0 < r <= 3) / n
    mrr = statistics.mean([1.0 / r if r else 0.0 for r in ranks])
    return dict(hit1=h1, hit3=h3, mrr=mrr)


if __name__ == "__main__":
    _bm25()
    gold = golden()
    print(f"golden={len(gold)}")

    from sentence_transformers import CrossEncoder
    t0 = time.time()
    ce = CrossEncoder(RERANKER, device="cpu", max_length=512)
    print(f"reranker loaded in {time.time()-t0:.0f}s")

    base_ranks, re_ranks = [], []
    t_re = 0.0
    for i, (q, gcode) in enumerate(gold):
        fused = hybrid.hybrid_search(q)          # danh sách đã RRF
        # ---- baseline: RRF top-3 (gộp theo doc_code) ----
        b = codes_of(fused, 3)
        base_ranks.append(b.index(gcode) + 1 if gcode in b else 0)
        # ---- rerank: chấm lại CAND ứng viên đầu ----
        cand = fused[:CAND]
        if cand:
            t1 = time.time()
            scores = ce.predict([(q, (c.get("text") or "")[:2000]) for c in cand])
            t_re += time.time() - t1
            order = np.argsort(-np.asarray(scores))
            rr = codes_of([cand[j] for j in order], 3)
        else:
            rr = []
        re_ranks.append(rr.index(gcode) + 1 if gcode in rr else 0)
        if (i + 1) % 20 == 0:
            print(f"  {i+1}/{len(gold)} …")

    n = len(gold)
    base, rer = metrics(base_ranks, n), metrics(re_ranks, n)
    rer["sec_per_query"] = t_re / n
    print("RRF only      :", {k: round(v, 3) for k, v in base.items()})
    print("RRF + reranker:", {k: round(v, 3) for k, v in rer.items()})

    labels = ["Hit@1", "Hit@3", "MRR"]
    va = [base["hit1"], base["hit3"], base["mrr"]]
    vb = [rer["hit1"], rer["hit3"], rer["mrr"]]
    x = np.arange(3); w = .36
    fig, ax = plt.subplots(figsize=(7.4, 4.4))
    ax.bar(x - w/2, va, w, label="Hybrid RRF (no rerank)", color="#2563EB")
    ax.bar(x + w/2, vb, w, label=f"+ BGE-reranker-v2-m3 (top-{CAND})", color="#10B981")
    for i, (p, qv) in enumerate(zip(va, vb)):
        ax.text(i - w/2, p + .015, f"{p:.2f}", ha="center", fontsize=9)
        ax.text(i + w/2, qv + .015, f"{qv:.2f}", ha="center", fontsize=9)
    ax.set_xticks(x); ax.set_xticklabels(labels); ax.set_ylim(0, 1.05)
    ax.set_ylabel("Score"); ax.set_title(f"RQ2 — Cross-encoder reranking impact (n={n})", fontweight="bold")
    ax.legend(fontsize=9); ax.grid(axis="y", alpha=.3)
    fig.tight_layout(); fig.savefig(OUT / "rerank_impact.pdf", bbox_inches="tight"); plt.close(fig)

    json.dump(dict(baseline=base, rerank=rer, cand=CAND, n=n), open("/tmp/rq2.json", "w"), indent=2)
    print("✓ rerank_impact.pdf + /tmp/rq2.json")
