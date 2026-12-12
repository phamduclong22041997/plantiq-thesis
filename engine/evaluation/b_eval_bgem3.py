"""B (phần 2) — Chạy lại TOÀN BỘ pipeline trên index BGE-M3 rồi so với MiniLM.
Đo: dense / BM25 / hybrid(RRF) + gating separation + top-k, dùng vector đã lưu ở .npy.
Xuất: reference/charts/bgem3_pipeline.pdf + results/b_pipeline.json
"""
from __future__ import annotations
import json, re, statistics
from pathlib import Path
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))


RES = Path(ROOT/"PlantIQ/engine/evaluation/results")
CH = Path(ROOT/"reference/charts")
OUT_SCOPE = ["Thủ đô nước Pháp là gì", "Giá vàng hôm nay", "Cách nấu phở bò",
             "Tổng thống Mỹ là ai", "Dự báo thời tiết ngày mai", "Cách chơi cờ vua"]


def clean_title(fn):
    s = fn.rsplit(".", 1)[0]
    s = re.sub(r"^[A-Z]{2,5}(?:-[A-Z0-9]+){1,4}\s*", "", s)
    s = re.sub(r"[._\s-]*(Rev|R|v|ver)[._\s-]*\d+.*$", "", s, flags=re.I)
    s = re.sub(r"_R\d+.*$", "", s)
    return re.sub(r"[_]+", " ", s).strip() or fn


def golden():
    docs = json.load(open(RES / "doc_codes.json", encoding="utf-8"))
    return [(clean_title(d["fn"]), d["code"].upper()) for d in docs if len(clean_title(d["fn"])) >= 6]


def rank(sims, codes, k):
    seen, top = set(), []
    for i in np.argsort(-sims):
        c = codes[i]
        if c and c not in seen:
            seen.add(c); top.append(c)
            if len(top) >= k: break
    return top


def rrf(lists, k=60):
    """lists: danh sách các list chỉ số chunk đã xếp hạng -> điểm RRF theo chunk."""
    sc = {}
    for L in lists:
        for r, i in enumerate(L):
            sc[i] = sc.get(i, 0.0) + 1.0 / (k + r + 1)
    return [i for i, _ in sorted(sc.items(), key=lambda x: -x[1])]


if __name__ == "__main__":
    D = np.load(RES / "bgem3_vectors.npy")
    payloads = json.load(open(RES / "bgem3_payloads.json", encoding="utf-8"))
    codes = [(p.get("doc_code") or "?").upper() for p in payloads]
    texts = [p.get("_document") or "" for p in payloads]
    gold = golden()
    print(f"vectors={D.shape} chunks={len(codes)} golden={len(gold)}", flush=True)

    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("BAAI/bge-m3", device="cpu"); m.max_seq_length = 512
    Q = m.encode([q for q, _ in gold], batch_size=8, normalize_embeddings=True,
                 convert_to_numpy=True, show_progress_bar=True)

    # BM25 (không phụ thuộc mô hình)
    from rank_bm25 import BM25Okapi
    bm = BM25Okapi([re.findall(r"\w+", t.lower()) for t in texts])

    res = {}
    for cfg in ["dense", "bm25", "hybrid"]:
        h1 = h3 = h5 = h10 = 0; mrr = []
        for qi, (q, g) in enumerate(gold):
            if cfg == "dense":
                top = rank(D @ Q[qi], codes, 10)
            elif cfg == "bm25":
                top = rank(np.asarray(bm.get_scores(re.findall(r"\w+", q.lower()))), codes, 10)
            else:
                dl = list(np.argsort(-(D @ Q[qi]))[:20])
                bl = list(np.argsort(-np.asarray(bm.get_scores(re.findall(r"\w+", q.lower()))))[:20])
                fused = rrf([dl, bl])
                seen, top = set(), []
                for i in fused:
                    c = codes[i]
                    if c and c not in seen:
                        seen.add(c); top.append(c)
                        if len(top) >= 10: break
            r = top.index(g) + 1 if g in top else 0
            h1 += r == 1; h3 += 0 < r <= 3; h5 += 0 < r <= 5; h10 += 0 < r <= 10
            mrr.append(1.0 / r if r else 0.0)
        n = len(gold)
        res[cfg] = dict(hit1=h1/n, hit3=h3/n, hit5=h5/n, hit10=h10/n, mrr=statistics.mean(mrr))
        print(f"  {cfg:7} Hit@1={res[cfg]['hit1']:.3f} Hit@3={res[cfg]['hit3']:.3f} "
              f"Hit@5={res[cfg]['hit5']:.3f} Hit@10={res[cfg]['hit10']:.3f} MRR={res[cfg]['mrr']:.3f}", flush=True)

    # gating: in-scope vs out-of-scope (dense top-1 cosine)
    ins = [float(np.max(D @ Q[qi])) for qi in range(len(gold))]
    Qo = m.encode(OUT_SCOPE, batch_size=8, normalize_embeddings=True, convert_to_numpy=True)
    outs = [float(np.max(D @ Qo[i])) for i in range(len(OUT_SCOPE))]
    gate = dict(in_mean=statistics.mean(ins), out_mean=statistics.mean(outs),
                in_min=min(ins), out_max=max(outs))
    print(f"  gating in={gate['in_mean']:.3f} out={gate['out_mean']:.3f} "
          f"(in_min={gate['in_min']:.3f}, out_max={gate['out_max']:.3f})", flush=True)

    json.dump(dict(pipeline=res, gating=gate, n=len(gold)), open(RES / "b_pipeline.json", "w"), indent=2)

    # hình: so MiniLM (cũ) vs BGE-M3 (mới) trên 3 cấu hình, Hit@3
    old = {"dense": 0.583, "bm25": 0.66, "hybrid": 0.636}
    labs = ["Dense", "BM25", "Hybrid (RRF)"]; keys = ["dense", "bm25", "hybrid"]
    x = np.arange(3); w = .36
    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    ax.bar(x - w/2, [old[k] for k in keys], w, label="MiniLM-384 index", color="#94A3B8")
    ax.bar(x + w/2, [res[k]["hit3"] for k in keys], w, label="BGE-M3-1024 index", color="#10B981")
    for i, k in enumerate(keys):
        ax.text(i - w/2, old[k]+.015, f"{old[k]:.2f}", ha="center", fontsize=9)
        ax.text(i + w/2, res[k]["hit3"]+.015, f"{res[k]['hit3']:.2f}", ha="center", fontsize=9)
    ax.set_xticks(x); ax.set_xticklabels(labs); ax.set_ylim(0, 1.05); ax.set_ylabel("Hit@3")
    ax.set_title(f"Full pipeline on the BGE-M3 index vs the MiniLM index (n={len(gold)})", fontweight="bold")
    ax.legend(); ax.grid(axis="y", alpha=.3)
    fig.tight_layout(); fig.savefig(CH / "bgem3_pipeline.pdf", bbox_inches="tight"); plt.close(fig)
    print("✓ bgem3_pipeline.pdf + results/b_pipeline.json", flush=True)
