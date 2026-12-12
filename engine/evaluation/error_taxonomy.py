"""Phân loại lỗi truy hồi có hệ thống trên bộ câu hỏi sinh từ nội dung.
Mỗi ca thất bại được gán một nguyên nhân có thể kiểm chứng, kèm tần suất."""
from __future__ import annotations
import json, re, collections, statistics
from pathlib import Path
import numpy as np

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))

RES = Path(__file__).parent/"results"
GEN = Path(ROOT/"data-collection/generated/questions.json")

# dấu hiệu OCR hỏng ở mức ký tự: dấu tiếng Việt bị tách rời
DIACRITIC_SPLIT = re.compile(r"[a-zA-ZÀ-ỹ]\s+[̀-͢]")

def topk(sims, codes, k=10):
    seen,out=set(),[]
    for i in np.argsort(-sims):
        c=codes[i]
        if c and c not in seen:
            seen.add(c); out.append(c)
            if len(out)>=k: break
    return out

if __name__ == "__main__":
    D = np.load(RES/"bgem3_vectors.npy")
    P = json.load(open(RES/"bgem3_payloads.json",encoding="utf-8"))
    codes = [(p.get("doc_code") or "?").upper() for p in P]
    types = {}
    for p in P:
        c=(p.get("doc_code") or "").upper()
        if c: types.setdefault(c, p.get("doc_type") or "?")
    # chunk nào của tài liệu nào bị OCR hỏng
    broken = {c for p,c in zip(P,codes) if DIACRITIC_SPLIT.search(p.get("_document") or "")}

    gen=[g for g in json.load(open(GEN,encoding="utf-8")) if g["in_scope"]]
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("BAAI/bge-m3", device="cpu"); m.max_seq_length=512
    Q = m.encode([g["question"] for g in gen], batch_size=8, normalize_embeddings=True,
                 convert_to_numpy=True, show_progress_bar=False)

    cats = collections.Counter(); detail=collections.defaultdict(list)
    for i,g in enumerate(gen):
        gold=g["doc_code"]; top=topk(D@Q[i], codes)
        rank = top.index(gold)+1 if gold in top else 0
        if rank==1: cats["Đúng ở hạng 1"]+=1; continue
        if 2<=rank<=3: cats["Đúng trong top-3"]+=1; continue
        # --- phân loại nguyên nhân thất bại ---
        if gold in broken:
            k="OCR hỏng ký tự (dấu tiếng Việt bị tách)"
        elif rank==0 and types.get(gold)=="Form":
            k="Biểu mẫu ít chữ — không đủ tín hiệu ngữ nghĩa"
        elif top and types.get(top[0]) != types.get(gold):
            k="Nhầm LOẠI tài liệu (trả về JD/SD thay vì SP/WI)"
        elif rank==0:
            k="Không lọt top-10 — nguyên nhân khác"
        else:
            k="Đúng nhưng xếp hạng thấp (4-10)"
        cats[k]+=1
        detail[k].append(dict(q=g["question"][:66], gold=gold, rank=rank, top1=top[0] if top else None))

    n=len(gen)
    print(f"PHÂN LOẠI {n} CÂU HỎI TRONG PHẠM VI\n")
    print(f"{'Nhóm':52} {'Số':>4} {'%':>6}")
    for k,v in cats.most_common():
        print(f"  {k:50} {v:>4} {100*v/n:>5.1f}%")
    print("\nVÍ DỤ TỪNG NHÓM LỖI:")
    for k,items in detail.items():
        print(f"\n[{k}]")
        for it in items[:3]:
            print(f"   rank={it['rank']} gold={it['gold']} top1={it['top1']}")
            print(f"     {it['q']}")
    json.dump(dict(counts=dict(cats), n=n,
                   examples={k:v[:5] for k,v in detail.items()}),
              open(RES/"error_taxonomy.json","w"), ensure_ascii=False, indent=1)
    print("\n✓ results/error_taxonomy.json")
