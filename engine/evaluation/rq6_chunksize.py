"""RQ6 — Ảnh hưởng của kích thước chunk (256 / 512 / 1024 ký tự-token) tới chất lượng truy hồi.
Không cần ổ gốc: ghép lại văn bản mỗi tài liệu từ các chunk trong Qdrant (khử overlap),
rồi chia lại theo từng kích thước và đo Hit@k/MRR bằng MiniLM (nhẹ, đủ để so sánh tương đối).
Xuất: reference/charts/chunksize.pdf + results/rq6.json
"""
from __future__ import annotations
import json, re, statistics, collections
from pathlib import Path
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from qdrant_client import QdrantClient

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))


CH = Path(ROOT/"reference/charts"); CH.mkdir(parents=True, exist_ok=True)
RES = Path(ROOT/"PlantIQ/engine/evaluation/results")
MINILM = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
SIZES = [256, 512, 1024, 2048, 4096]   # ký tự mỗi chunk (2048 = cấu hình production)
OVERLAP_RATIO = 0.125           # 64/512 giữ nguyên tỉ lệ overlap như hệ thống thật


def clean_title(fn: str) -> str:
    s = fn.rsplit(".", 1)[0]
    s = re.sub(r"^[A-Z]{2,5}(?:-[A-Z0-9]+){1,4}\s*", "", s)
    s = re.sub(r"[._\s-]*(Rev|R|v|ver)[._\s-]*\d+.*$", "", s, flags=re.I)
    s = re.sub(r"_R\d+.*$", "", s)
    return re.sub(r"[_]+", " ", s).strip() or fn


def golden():
    docs = json.load(open(RES / "doc_codes.json", encoding="utf-8"))
    return [(clean_title(d["fn"]), d["code"].upper()) for d in docs if len(clean_title(d["fn"])) >= 6]


def join_overlap(a: str, b: str, maxov: int = 400) -> str:
    """Nối a+b, bỏ phần đuôi a trùng đầu b (khử overlap do chunking)."""
    lim = min(len(a), len(b), maxov)
    for k in range(lim, 20, -1):
        if a[-k:] == b[:k]:
            return a + b[k:]
    return a + b


def reconstruct():
    """Ghép chunk -> văn bản từng tài liệu (theo _sid = docid::index)."""
    c = QdrantClient(url="http://localhost:6333"); rows, off = [], None
    while True:
        b, off = c.scroll("plantiq_kb", with_payload=True, with_vectors=False, limit=1000, offset=off)
        rows.extend(b)
        if off is None:
            break
    per = collections.defaultdict(list)
    for r in rows:
        p = r.payload or {}
        sid = p.get("_sid") or ""
        did, _, idx = sid.partition("::")
        try:
            idx = int(idx)
        except ValueError:
            idx = 0
        per[did].append((idx, p.get("_document") or "", (p.get("doc_code") or "?").upper()))
    docs = []
    for did, parts in per.items():
        parts.sort(key=lambda x: x[0])
        text = ""
        for _, t, _c in parts:
            text = t if not text else join_overlap(text, t)
        docs.append(dict(doc_id=did, code=parts[0][2], text=text))
    return docs


def rechunk(text: str, size: int) -> list[str]:
    ov = int(size * OVERLAP_RATIO)
    step = max(size - ov, 1)
    return [text[i:i + size] for i in range(0, max(len(text), 1), step) if text[i:i + size].strip()]


def evaluate(docs, size, model, gold):
    chunks, codes = [], []
    for d in docs:
        for ch in rechunk(d["text"], size):
            chunks.append(ch); codes.append(d["code"])
    D = model.encode(chunks, batch_size=32, normalize_embeddings=True, convert_to_numpy=True,
                     show_progress_bar=False)
    Q = model.encode([q for q, _ in gold], batch_size=32, normalize_embeddings=True, convert_to_numpy=True)
    h1 = h3 = 0; mrr = []
    for qi, (_, g) in enumerate(gold):
        sims = D @ Q[qi]
        order = np.argsort(-sims); seen, top = set(), []
        for i in order:
            cc = codes[i]
            if cc and cc not in seen:
                seen.add(cc); top.append(cc)
                if len(top) >= 10:
                    break
        r = top.index(g) + 1 if g in top else 0
        h1 += r == 1; h3 += 0 < r <= 3
        mrr.append(1.0 / r if r else 0.0)
    n = len(gold)
    res = dict(size=size, n_chunks=len(chunks), hit1=h1 / n, hit3=h3 / n, mrr=statistics.mean(mrr),
               avg_len=statistics.mean([len(c) for c in chunks]))
    print(f"  size={size:5} chunks={len(chunks):5} Hit@1={res['hit1']:.3f} Hit@3={res['hit3']:.3f} MRR={res['mrr']:.3f}", flush=True)
    return res


if __name__ == "__main__":
    docs = reconstruct(); gold = golden()
    print(f"ghép lại {len(docs)} tài liệu, tổng {sum(len(d['text']) for d in docs):,} ký tự; golden={len(gold)}", flush=True)
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(MINILM, device="cpu")
    out = [evaluate(docs, s, m, gold) for s in SIZES]

    x = np.arange(len(SIZES)); w = .27
    fig, ax = plt.subplots(figsize=(7.4, 4.4))
    for k, (lab, col) in enumerate([("Hit@1", "#2563EB"), ("Hit@3", "#10B981"), ("MRR", "#7c3aed")]):
        key = ["hit1", "hit3", "mrr"][k]
        v = [o[key] for o in out]
        ax.bar(x + (k - 1) * w, v, w, label=lab, color=col)
        for i, vv in enumerate(v):
            ax.text(i + (k - 1) * w, vv + .015, f"{vv:.2f}", ha="center", fontsize=8)
    ax.set_xticks(x); ax.set_xticklabels([f"{s}\n(~{s//4} tok)\n{o['n_chunks']} chunks" for s, o in zip(SIZES, out)], fontsize=8)
    ax.set_ylim(0, 1.02); ax.set_ylabel("Score")
    ax.set_title(f"RQ6 — Chunk size vs retrieval, MiniLM 128-token encoder (n={len(gold)})", fontweight="bold")
    ax.set_xlabel("Chunk size (characters)")
    ax.legend(); ax.grid(axis="y", alpha=.3)
    fig.tight_layout(); fig.savefig(CH / "chunksize.pdf", bbox_inches="tight"); plt.close(fig)
    json.dump(out, open(RES / "rq6.json", "w"), indent=2)
    print("✓ chunksize.pdf + results/rq6.json", flush=True)
