"""Vá RQ5: chạy lại RIÊNG MiniLM ở max_seq mặc định (128 — đúng như engine đang dùng),
ghép với kết quả BGE-M3 đã có trong /tmp/rq5.json, vẽ lại biểu đồ.
Lý do: lần chạy trước ép MiniLM lên 512 token (vượt cửa sổ gốc 128) làm kết quả bị sai lệch.
"""
from __future__ import annotations
import json
from evaluation.rq5_embeddings import (MINILM, load_corpus, golden, evaluate, figure)

if __name__ == "__main__":
    old = json.load(open("/tmp/rq5.json", encoding="utf-8"))
    b = old["bgem3"]
    print(f"giữ nguyên BGE-M3: Hit@3={b['hit3']:.3f} MRR={b['mrr']:.3f} max_seq={b.get('max_seq')}")
    texts, codes = load_corpus(); gold = golden()
    a = evaluate(MINILM, texts, codes, gold)          # mặc định 128
    print(f"MiniLM (mặc định {a['max_seq']} token): Hit@3={a['hit3']:.3f} MRR={a['mrr']:.3f}")
    figure(a, b)
    json.dump(dict(minilm=a, bgem3=b), open("/tmp/rq5.json", "w"), indent=2)
    print("✓ đã vá /tmp/rq5.json + embed_compare.pdf")
