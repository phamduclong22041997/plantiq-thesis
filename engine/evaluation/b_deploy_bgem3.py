"""B — Đưa BGE-M3 thành index chính thức.
1) Mã hoá 724 chunk bằng BGE-M3 (1024-dim), LƯU vector ra .npy (không mất công chạy lại).
2) Tạo collection Qdrant mới `plantiq_kb_bgem3` và nạp vào (giữ nguyên collection 384-dim cũ).
"""
from __future__ import annotations
import json, time
from pathlib import Path
import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))


OUT = Path(ROOT/"PlantIQ/engine/evaluation/results")
OUT.mkdir(parents=True, exist_ok=True)
SRC, DST = "plantiq_kb", "plantiq_kb_bgem3"
URL = "http://localhost:6333"


def fetch():
    c = QdrantClient(url=URL); rows, off = [], None
    while True:
        b, off = c.scroll(SRC, with_payload=True, with_vectors=False, limit=1000, offset=off)
        rows.extend(b)
        if off is None:
            break
    return rows


if __name__ == "__main__":
    rows = fetch()
    payloads = [r.payload or {} for r in rows]
    texts = [p.get("_document") or "" for p in payloads]
    keep = [i for i, t in enumerate(texts) if t.strip()]
    payloads = [payloads[i] for i in keep]; texts = [texts[i] for i in keep]
    print(f"chunk cần mã hoá: {len(texts)}", flush=True)

    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("BAAI/bge-m3", device="cpu"); m.max_seq_length = 512
    t0 = time.time()
    D = m.encode(texts, batch_size=8, normalize_embeddings=True,
                 show_progress_bar=True, convert_to_numpy=True)
    dt = time.time() - t0
    print(f"mã hoá xong {D.shape} trong {dt/60:.1f} phút ({dt/len(texts):.2f}s/chunk)", flush=True)

    # LƯU LẠI để không phải chạy lại
    np.save(OUT / "bgem3_vectors.npy", D.astype("float32"))
    json.dump(payloads, open(OUT / "bgem3_payloads.json", "w"), ensure_ascii=False)
    print(f"đã lưu vector -> {OUT/'bgem3_vectors.npy'}", flush=True)

    # Nạp vào Qdrant collection mới
    c = QdrantClient(url=URL)
    if c.collection_exists(DST):
        c.delete_collection(DST)
    c.create_collection(DST, vectors_config=VectorParams(size=int(D.shape[1]), distance=Distance.COSINE))
    B = 256
    for i in range(0, len(D), B):
        pts = [PointStruct(id=i + j, vector=D[i + j].tolist(), payload=payloads[i + j])
               for j in range(min(B, len(D) - i))]
        c.upsert(DST, points=pts)
    print(f"đã nạp {c.count(DST).count} điểm vào '{DST}' ✓", flush=True)
