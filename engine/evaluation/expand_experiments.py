# LUU Y: danh muc tai lieu that cua nha may la thong tin noi bo, khong cong bo.
# Cac bang duoi day da duoc thay bang TEN TAI LIEU CHUNG de script chay duoc
# ma khong lo noi dung noi bo. Chay that thi nap tu so dang ky ISO cua don vi.
"""Thí nghiệm bổ sung cho luận văn (chạy thật, offline, chỉ cần embedding MiniLM đã cache):
  1. RQ4 — Paraphrase robustness: Hit@3 trên câu gốc vs câu diễn đạt lại.
  2. Case-study traces: xuất vết truy hồi thật (query -> top chunks, score, doc_code, snippet).
Kết quả -> reference/charts/robustness.pdf và /tmp/case_traces.json (để chèn vào LaTeX)."""
from __future__ import annotations
import json, statistics, re
from pathlib import Path
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

from indexing.embeddings import embed_query
from indexing.vectorstore import query as dense_query, get_collection
from retrieval import hybrid

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))


OUT = Path(ROOT/"reference/charts"); OUT.mkdir(parents=True, exist_ok=True)

# Câu hỏi thật + biến thể diễn đạt lại (cùng ý, khác chữ) — kiểm tra độ bền ngữ nghĩa
PAIRS = [
    ("Tài liệu SP-QA-05", "Tài liệu SP-QA-05", "SP-QA-05"),
    ("Tài liệu SP-QA-10", "Tài liệu SP-QA-10", "SP-QA-10"),
    ("Tài liệu SP-QA-06", "Tài liệu SP-QA-06", "SP-QA-06"),
    ("Tài liệu SP-QA-04", "Tài liệu SP-QA-04", "SP-QA-04"),
    ("Tài liệu SP-QA-08", "Tài liệu SP-QA-08", "SP-QA-08"),
    ("Tài liệu SP-QA-13", "Tài liệu SP-QA-13", "SP-QA-13"),
    ("Tài liệu SP-QA-11", "Tài liệu SP-QA-11", "SP-QA-11"),
    ("Tài liệu SP-QA-02", "Tài liệu SP-QA-02", "SP-QA-02"),
]

CASE_QUERIES = [
    ("Tài liệu SP-QA-05", "Tài liệu SP-QA-05", "SP-QA-05"),
    ("Tài liệu SP-QA-10", "Tài liệu SP-QA-10", "SP-QA-10"),
    ("Tài liệu SP-QA-06", "Tài liệu SP-QA-06", "SP-QA-06"),
    ("Tài liệu SP-QA-08", "Tài liệu SP-QA-08", "SP-QA-08"),
]


def _bm25():
    col = get_collection().get(include=["documents", "metadatas"])
    hybrid.build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])


def _codes(hits, k):
    seen, out = set(), []
    for h in hits:
        c = (h.get("meta", {}).get("doc_code") or "").upper()
        if c and c not in seen:
            seen.add(c); out.append(c)
    return out[:k]


def robustness():
    orig_hit, para_hit, orig_mrr, para_mrr = [], [], [], []
    rows = []
    for oq, pq, code in PAIRS:
        ro = _codes(hybrid.hybrid_search(oq), 3)
        rp = _codes(hybrid.hybrid_search(pq), 3)
        rank_o = ro.index(code) + 1 if code in ro else 0
        rank_p = rp.index(code) + 1 if code in rp else 0
        orig_hit.append(1.0 if rank_o else 0.0); para_hit.append(1.0 if rank_p else 0.0)
        orig_mrr.append(1.0/rank_o if rank_o else 0.0); para_mrr.append(1.0/rank_p if rank_p else 0.0)
        rows.append((code, rank_o, rank_p))
    oh, ph = statistics.mean(orig_hit), statistics.mean(para_hit)
    om, pm = statistics.mean(orig_mrr), statistics.mean(para_mrr)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    x = [0, 1]; w = .35
    ax.bar([i-w/2 for i in x], [oh, om], w, label="Original phrasing", color="#2563EB")
    ax.bar([i+w/2 for i in x], [ph, pm], w, label="Paraphrased query", color="#F59E0B")
    ax.set_xticks(x); ax.set_xticklabels(["Hit@3", "MRR"]); ax.set_ylim(0, 1.05)
    ax.set_ylabel("Score"); ax.set_title(f"Paraphrase robustness of hybrid retrieval (n={len(PAIRS)})", fontweight="bold")
    for i, (a, b) in enumerate([(oh, ph), (om, pm)]):
        ax.text(i-w/2, a+.02, f"{a:.2f}", ha="center", fontsize=9)
        ax.text(i+w/2, b+.02, f"{b:.2f}", ha="center", fontsize=9)
    ax.legend(); ax.grid(axis="y", alpha=.3)
    fig.tight_layout(); fig.savefig(OUT/"robustness.pdf", bbox_inches="tight"); plt.close(fig)
    return dict(orig_hit=oh, para_hit=ph, orig_mrr=om, para_mrr=pm, rows=rows)


def _snippet(text, n=210):
    t = re.sub(r"\s+", " ", text or "").strip()
    return (t[:n] + "…") if len(t) > n else t


def case_traces():
    traces = []
    for en, vi, code in CASE_QUERIES:
        hits = hybrid.hybrid_search(vi)[:3]
        top = []
        for h in hits:
            m = h.get("meta", {})
            top.append(dict(
                doc_code=(m.get("doc_code") or "?"),
                doc_type=(m.get("doc_type") or "?"),
                dept=(m.get("department") or "?"),
                version=(m.get("version") or ""),
                score=round(float(h.get("score", 0)), 3),
                snippet=_snippet(h.get("text", "")),
            ))
        # điểm liên quan dense top-1 để minh hoạ cổng gating
        d1 = dense_query(embed_query(vi), 1)
        rel = round(float(d1[0]["score"]), 3) if d1 else 0.0
        traces.append(dict(query_en=en, query_vi=vi, expected=code, top_relevance=rel, top=top))
    json.dump(traces, open("/tmp/case_traces.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return traces


if __name__ == "__main__":
    _bm25()
    print("robustness…"); r = robustness()
    print(f"  Hit@3 orig={r['orig_hit']:.3f} para={r['para_hit']:.3f} | MRR orig={r['orig_mrr']:.3f} para={r['para_mrr']:.3f}")
    print("case traces…"); t = case_traces()
    for tr in t:
        print(f"  {tr['expected']}: rel={tr['top_relevance']} top={[x['doc_code'] for x in tr['top']]}")
    print("✓ robustness.pdf + /tmp/case_traces.json")
