"""RQ5 — So sánh embedding: MiniLM-384 (light) vs BGE-M3-1024 (server), CHẠY THẬT.
Dùng chung 724 chunk + bộ vàng 132 câu; chỉ đổi mô hình mã hoá (dense-only, công bằng).
Xuất: reference/charts/embed_compare.pdf + /tmp/rq5.json
"""
from __future__ import annotations
import json, re, statistics, time
from pathlib import Path
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from qdrant_client import QdrantClient

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))


OUT = Path(ROOT/"reference/charts"); OUT.mkdir(parents=True, exist_ok=True)
MINILM = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
BGEM3 = "BAAI/bge-m3"


def clean_title(fn: str) -> str:
    s = fn.rsplit(".", 1)[0]
    s = re.sub(r"^[A-Z]{2,5}(?:-[A-Z0-9]+){1,4}\s*", "", s)
    s = re.sub(r"[._\s-]*(Rev|R|v|ver)[._\s-]*\d+.*$", "", s, flags=re.I)
    s = re.sub(r"_R\d+.*$", "", s)
    return re.sub(r"[_]+", " ", s).strip() or fn


def load_corpus():
    c = QdrantClient(url="http://localhost:6333"); rows, off = [], None
    while True:
        b, off = c.scroll("plantiq_kb", with_payload=True, with_vectors=False, limit=1000, offset=off)
        rows.extend(b)
        if off is None:
            break
    texts = [(r.payload.get("_document") or "") for r in rows]
    codes = [(r.payload.get("doc_code") or "?").upper() for r in rows]
    keep = [i for i, t in enumerate(texts) if t.strip()]
    return [texts[i] for i in keep], [codes[i] for i in keep]


def golden():
    docs = json.load(open("/tmp/doc_codes.json", encoding="utf-8"))
    g = []
    for d in docs:
        q = clean_title(d["fn"])
        if len(q) >= 6:
            g.append((q, d["code"].upper()))
    return g


def rank_codes(sims: np.ndarray, codes: list[str], k: int) -> list[str]:
    """Gộp theo doc_code, giữ điểm cao nhất mỗi mã."""
    order = np.argsort(-sims)
    seen, out = set(), []
    for i in order:
        c = codes[i]
        if c and c not in seen:
            seen.add(c); out.append(c)
            if len(out) >= k:
                break
    return out


def evaluate(model_name: str, texts, codes, gold, batch=16, max_seq=None):
    """max_seq=None -> giữ nguyên mặc định của mô hình (MiniLM = 128, đúng như engine đang chạy)."""
    from sentence_transformers import SentenceTransformer
    t0 = time.time()
    m = SentenceTransformer(model_name, device="cpu")
    if max_seq:
        m.max_seq_length = max_seq
    D = m.encode(texts, batch_size=batch, normalize_embeddings=True,
                 show_progress_bar=True, convert_to_numpy=True)
    enc_t = time.time() - t0
    Q = m.encode([q for q, _ in gold], batch_size=batch, normalize_embeddings=True,
                 convert_to_numpy=True)
    h1 = h3 = h5 = 0; mrr = []
    for qi, (_, gcode) in enumerate(gold):
        sims = D @ Q[qi]
        top = rank_codes(sims, codes, 10)
        r = top.index(gcode) + 1 if gcode in top else 0
        h1 += r == 1; h3 += 0 < r <= 3; h5 += 0 < r <= 5
        mrr.append(1.0 / r if r else 0.0)
    n = len(gold)
    res = dict(model=model_name, dim=int(D.shape[1]), n=n, max_seq=int(m.max_seq_length),
               hit1=h1 / n, hit3=h3 / n, hit5=h5 / n, mrr=statistics.mean(mrr),
               encode_sec=enc_t, sec_per_chunk=enc_t / max(len(texts), 1))
    print(f"  {model_name}: dim={res['dim']} Hit@1={res['hit1']:.3f} Hit@3={res['hit3']:.3f} "
          f"Hit@5={res['hit5']:.3f} MRR={res['mrr']:.3f} encode={enc_t:.0f}s")
    return res


def figure(a, b):
    labels = ["Hit@1", "Hit@3", "Hit@5", "MRR"]
    va = [a["hit1"], a["hit3"], a["hit5"], a["mrr"]]
    vb = [b["hit1"], b["hit3"], b["hit5"], b["mrr"]]
    x = np.arange(len(labels)); w = .36
    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    ax.bar(x - w/2, va, w, label=f"MiniLM-384 (light, {a['sec_per_chunk']*1000:.0f} ms/chunk)", color="#2563EB")
    ax.bar(x + w/2, vb, w, label=f"BGE-M3-1024 (server, {b['sec_per_chunk']*1000:.0f} ms/chunk)", color="#10B981")
    for i, (p, q) in enumerate(zip(va, vb)):
        ax.text(i - w/2, p + .015, f"{p:.2f}", ha="center", fontsize=9)
        ax.text(i + w/2, q + .015, f"{q:.2f}", ha="center", fontsize=9)
    ax.set_xticks(x); ax.set_xticklabels(labels); ax.set_ylim(0, 1.05)
    ax.set_ylabel("Score"); ax.set_title(f"RQ5 — Embedding model comparison (dense-only, n={a['n']})", fontweight="bold")
    ax.legend(fontsize=9); ax.grid(axis="y", alpha=.3)
    fig.tight_layout(); fig.savefig(OUT / "embed_compare.pdf", bbox_inches="tight"); plt.close(fig)


if __name__ == "__main__":
    texts, codes = load_corpus(); gold = golden()
    print(f"corpus={len(texts)} chunks, golden={len(gold)} queries")
    a = evaluate(MINILM, texts, codes, gold)                  # mặc định 128 (như engine)
    b = evaluate(BGEM3, texts, codes, gold, batch=8, max_seq=512)  # phủ trọn chunk 512 token
    figure(a, b)
    json.dump(dict(minilm=a, bgem3=b), open("/tmp/rq5.json", "w"), indent=2)
    print("✓ embed_compare.pdf + /tmp/rq5.json")
