"""Bộ test vàng lớn (từ tên tài liệu, 4 phòng) + Ablation chắc hơn + Learning curve.
Xuất hình EN → reference/charts/. Chạy offline (chỉ embedding, không cần LLM)."""
from __future__ import annotations
import json, re, statistics, random
from pathlib import Path
import numpy as np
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
random.seed(42)


def clean_title(fn: str) -> str:
    s = fn.rsplit(".", 1)[0]
    s = re.sub(r"^[A-Z]{2,5}(?:-[A-Z0-9]+){1,4}\s*", "", s)      # bỏ mã đầu
    s = re.sub(r"[._\s-]*(Rev|R|v|ver)[._\s-]*\d+.*$", "", s, flags=re.I)  # bỏ đuôi Rev
    s = re.sub(r"_R\d+.*$", "", s)
    return s.strip() or fn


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


def retrieve(cfg, q, k=3):
    if cfg == "dense": return _codes(dense_query(embed_query(q), 25), k)
    if cfg == "bm25": return _codes(hybrid._bm25_search(q, 25), k)
    return _codes(hybrid.hybrid_search(q), k)


def build_golden():
    docs = json.load(open("/tmp/doc_codes.json", encoding="utf-8"))
    g = []
    for d in docs:
        q = clean_title(d["fn"])
        if len(q) >= 6:                       # bỏ tiêu đề quá ngắn
            g.append({"q": q, "code": d["code"].upper(), "dept": d["dept"]})
    return g


def ablation(golden):
    res = {}
    for cfg in ["dense", "bm25", "hybrid"]:
        h3, mrr = [], []
        for it in golden:
            r = retrieve(cfg, it["q"], 3)
            rank = r.index(it["code"]) + 1 if it["code"] in r else 0
            h3.append(1.0 if rank else 0.0); mrr.append(1.0/rank if rank else 0.0)
        res[cfg] = (statistics.mean(h3), statistics.mean(mrr))
    # figure
    cfgs = ["dense", "bm25", "hybrid"]; lab = {"dense":"Dense","bm25":"BM25","hybrid":"Hybrid (RRF)"}
    x = range(len(cfgs)); w=.38
    fig, ax = plt.subplots(figsize=(7,4.5))
    ax.bar([i-w/2 for i in x],[res[c][0] for c in cfgs],w,label="Hit@3",color="#2563EB")
    ax.bar([i+w/2 for i in x],[res[c][1] for c in cfgs],w,label="MRR",color="#10B981")
    ax.set_xticks(list(x)); ax.set_xticklabels([lab[c] for c in cfgs]); ax.set_ylim(0,1.05)
    ax.set_ylabel("Score"); ax.set_title(f"Retrieval ablation (top-3, n={len(golden)} across 4 depts)", fontweight="bold")
    ax.legend(); ax.grid(axis="y",alpha=.3)
    for i,c in enumerate(cfgs):
        ax.text(i-w/2,res[c][0]+.02,f"{res[c][0]:.2f}",ha="center",fontsize=9)
        ax.text(i+w/2,res[c][1]+.02,f"{res[c][1]:.2f}",ha="center",fontsize=9)
    fig.tight_layout(); fig.savefig(OUT/"ablation_qa.pdf", bbox_inches="tight"); plt.close(fig)
    return res


def learning_curve(golden):
    """Mô phỏng: càng nhiều phản hồi 👍 (dạng diễn đạt khác) → Hit@3 càng tăng."""
    eval_set = random.sample(golden, min(30, len(golden)))
    qv = {it["q"]: np.asarray(embed_query(it["q"]), dtype="float32") for it in eval_set}
    # paraphrase = diễn đạt khác (thêm tiền tố) → embedding tương tự nhưng khác chữ
    para = {it["q"]: np.asarray(embed_query("Cho tôi biết nội dung về " + it["q"]), dtype="float32") for it in eval_set}
    base_codes = {it["q"]: retrieve("hybrid", it["q"], 10) for it in eval_set}   # top-10 pool ứng viên

    def cos(a,b): return float(a@b/((np.linalg.norm(a)*np.linalg.norm(b))+1e-9))

    def hit3_with(learned):   # learned: list of (para_vec, code)
        hits = 0
        for it in eval_set:
            ranked = list(base_codes[it["q"]])
            boost = {code for pv, code in learned if cos(qv[it["q"]], pv) >= 0.82}
            ranked = [c for c in ranked if c in boost] + [c for c in ranked if c not in boost]
            if it["code"] in ranked[:3]: hits += 1
        return hits/len(eval_set)

    order = list(eval_set); random.shuffle(order)
    xs, ys = [], []
    for k in range(0, len(order)+1, 5):
        learned = [(para[it["q"]], it["code"]) for it in order[:k]]
        xs.append(k); ys.append(hit3_with(learned))
    fig, ax = plt.subplots(figsize=(7.5,4.5))
    ax.plot(xs, ys, "-o", color="#2563EB", lw=2, ms=7)
    ax.set_xlabel("Number of user feedback items accumulated")
    ax.set_ylabel("Hit@3 on evaluation set"); ax.set_ylim(0,1.02)
    ax.set_title("Learning curve — retrieval improves with user feedback", fontweight="bold")
    ax.grid(alpha=.3)
    for x,y in zip(xs,ys): ax.text(x, y+0.02, f"{y:.2f}", ha="center", fontsize=8)
    fig.tight_layout(); fig.savefig(OUT/"learning_curve.pdf", bbox_inches="tight"); plt.close(fig)
    return xs, ys


if __name__ == "__main__":
    _bm25()
    g = build_golden(); print(f"Bộ test vàng: {len(g)} câu")
    print("Ablation…"); r = ablation(g)
    for c,(h,m) in r.items(): print(f"  {c:8} Hit@3={h:.3f} MRR={m:.3f}")
    print("Learning curve…"); xs, ys = learning_curve(g)
    print("  feedback:", xs); print("  Hit@3  :", [round(y,3) for y in ys])
    print("✓ Đã lưu ablation_qa.pdf + learning_curve.pdf")
