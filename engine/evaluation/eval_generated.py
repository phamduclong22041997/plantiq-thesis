"""Đánh giá bộ câu hỏi sinh từ nội dung, so với bộ cũ sinh từ tiêu đề.
Chạy trên index BGE-M3 đã lưu vector (.npy) -> không cần Qdrant."""
from __future__ import annotations
import json, re, statistics
from pathlib import Path
import numpy as np

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))

RES = Path(__file__).parent/"results"
GEN = Path(ROOT/"data-collection/generated/questions.json")

def rank_codes(sims, codes, k=10):
    seen, out = set(), []
    for i in np.argsort(-sims):
        c = codes[i]
        if c and c not in seen:
            seen.add(c); out.append(c)
            if len(out) >= k: break
    return out

def clean_title(fn):
    s = fn.rsplit(".",1)[0]
    s = re.sub(r"^[A-Z]{2,5}(?:-[A-Z0-9]+){1,4}\s*","",s)
    s = re.sub(r"[._\s-]*(Rev|R|v|ver)[._\s-]*\d+.*$","",s,flags=re.I)
    return re.sub(r"[_]+"," ",re.sub(r"_R\d+.*$","",s)).strip() or fn

if __name__ == "__main__":
    D = np.load(RES/"bgem3_vectors.npy")
    P = json.load(open(RES/"bgem3_payloads.json",encoding="utf-8"))
    codes = [(p.get("doc_code") or "?").upper() for p in P]

    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("BAAI/bge-m3", device="cpu"); m.max_seq_length = 512

    def score(pairs, label):
        Q = m.encode([q for q,_ in pairs], batch_size=8, normalize_embeddings=True,
                     convert_to_numpy=True, show_progress_bar=False)
        h1=h3=0; mrr=[]
        for i,(q,g) in enumerate(pairs):
            top = rank_codes(D @ Q[i], codes)
            r = top.index(g)+1 if g in top else 0
            h1 += r==1; h3 += 0<r<=3; mrr.append(1/r if r else 0)
        n=len(pairs)
        print(f"  {label:34} n={n:4}  Hit@1={h1/n:.3f}  Hit@3={h3/n:.3f}  MRR={statistics.mean(mrr):.3f}")
        return dict(n=n, hit1=h1/n, hit3=h3/n, mrr=statistics.mean(mrr))

    # bộ CŨ: sinh từ tiêu đề
    docs = json.load(open(RES/"doc_codes.json",encoding="utf-8"))
    old = [(clean_title(d["fn"]), d["code"].upper()) for d in docs if len(clean_title(d["fn"]))>=6]
    # bộ MỚI: sinh từ nội dung
    gen = json.load(open(GEN,encoding="utf-8"))
    new = [(g["question"], g["doc_code"]) for g in gen if g["in_scope"]]

    print("ĐỐI CHIẾU ĐỘ KHÓ (cùng index BGE-M3):")
    r_old = score(old, "CŨ  - sinh từ TIÊU ĐỀ")
    r_new = score(new, "MỚI - sinh từ NỘI DUNG")

    # gating: điểm top-1 của câu ngoài phạm vi
    out = [g["question"] for g in gen if not g["in_scope"]]
    Qo = m.encode(out, batch_size=8, normalize_embeddings=True, convert_to_numpy=True)
    Qi = m.encode([q for q,_ in new], batch_size=8, normalize_embeddings=True, convert_to_numpy=True)
    s_in  = [float(np.max(D@Qi[i])) for i in range(len(new))]
    s_out = [float(np.max(D@Qo[i])) for i in range(len(out))]
    tiers = {}
    for g,sc in zip([g for g in gen if not g["in_scope"]], s_out):
        tiers.setdefault(g["persona"],[]).append(sc)
    print(f"\nGATING  in-scope mean={statistics.mean(s_in):.3f}")
    for t in sorted(tiers): print(f"  {t}: mean={statistics.mean(tiers[t]):.3f} max={max(tiers[t]):.3f}")
    best=None
    for tau in np.arange(0.30,0.80,0.01):
        tpr=sum(1 for s in s_in if s>=tau)/len(s_in); tnr=sum(1 for s in s_out if s<tau)/len(s_out)
        if best is None or (tpr+tnr)/2>best[3]: best=(float(tau),tpr,tnr,(tpr+tnr)/2)
    print(f"  τ tối ưu={best[0]:.2f} -> nhận in={best[1]:.1%}, từ chối out={best[2]:.1%}")
    json.dump(dict(old=r_old,new=r_new,in_mean=statistics.mean(s_in),
                   out_by_tier={k:dict(mean=statistics.mean(v),max=max(v),n=len(v)) for k,v in tiers.items()},
                   tau_best=best[0], tau_in=best[1], tau_out=best[2]),
              open(RES/"generated_eval.json","w"), indent=2)
    print("\n✓ results/generated_eval.json")
