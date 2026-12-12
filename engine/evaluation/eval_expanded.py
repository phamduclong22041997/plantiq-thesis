"""So sánh chất lượng truy hồi TRƯỚC và SAU khi mở rộng kho (724 -> 1456 chunk).
Dùng CÙNG bộ câu hỏi để phép so sánh công bằng."""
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

def clean_title(fn):
    s = fn.rsplit(".",1)[0]
    s = re.sub(r"^[A-Z]{2,5}(?:-[A-Z0-9]+){1,4}\s*","",s)
    s = re.sub(r"[._\s-]*(Rev|R|v|ver)[._\s-]*\d+.*$","",s,flags=re.I)
    return re.sub(r"[_]+"," ",re.sub(r"_R\d+.*$","",s)).strip() or fn

def rank_codes(sims, codes, k=10):
    seen,out=set(),[]
    for i in np.argsort(-sims):
        c=codes[i]
        if c and c not in seen:
            seen.add(c); out.append(c)
            if len(out)>=k: break
    return out

def evaluate(D, codes, pairs, m):
    Q = m.encode([q for q,_ in pairs], batch_size=8, normalize_embeddings=True,
                 convert_to_numpy=True, show_progress_bar=False)
    h1=h3=0; mrr=[]
    for i,(q,g) in enumerate(pairs):
        top = rank_codes(D @ Q[i], codes)
        r = top.index(g)+1 if g in top else 0
        h1 += r==1; h3 += 0<r<=3; mrr.append(1/r if r else 0)
    n=len(pairs)
    return dict(n=n, hit1=h1/n, hit3=h3/n, mrr=statistics.mean(mrr))

if __name__ == "__main__":
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("BAAI/bge-m3", device="cpu"); m.max_seq_length = 512

    sets = {}
    docs = json.load(open(RES/"doc_codes.json",encoding="utf-8"))
    sets["Bộ 132 (từ tiêu đề)"] = [(clean_title(d["fn"]), d["code"].upper())
                                   for d in docs if len(clean_title(d["fn"]))>=6]
    gen = json.load(open(GEN,encoding="utf-8"))
    sets["Bộ 155 (từ nội dung)"] = [(g["question"], g["doc_code"]) for g in gen if g["in_scope"]]

    out = {}
    for tag, vf, pf in [("TRƯỚC (724 chunk)","bgem3_vectors.npy","bgem3_payloads.json"),
                        ("SAU  (1456 chunk)","bgem3_vectors_v2.npy","bgem3_payloads_v2.json")]:
        D = np.load(RES/vf)
        codes = [(p.get("doc_code") or "?").upper() for p in json.load(open(RES/pf,encoding="utf-8"))]
        print(f"\n{tag}  — {len(codes)} chunk")
        for name, pairs in sets.items():
            r = evaluate(D, codes, pairs, m)
            out[f"{tag}|{name}"] = r
            print(f"   {name:24} Hit@1={r['hit1']:.3f}  Hit@3={r['hit3']:.3f}  MRR={r['mrr']:.3f}")
    json.dump(out, open(RES/"expanded_eval.json","w"), indent=2, ensure_ascii=False)
    print("\n✓ results/expanded_eval.json")
