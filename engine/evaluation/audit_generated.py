"""Soi chất lượng bộ câu hỏi tự sinh: tìm câu nhãn sai / không trả lời được."""
import json, statistics
from pathlib import Path
import numpy as np
RES = Path(__file__).parent/"results"
GEN = Path(ROOT/"data-collection/generated/questions.json")
D = np.load(RES/"bgem3_vectors.npy")
P = json.load(open(RES/"bgem3_payloads.json",encoding="utf-8"))
codes = [(p.get("doc_code") or "?").upper() for p in P]
gen = [g for g in json.load(open(GEN,encoding="utf-8")) if g["in_scope"]]

from sentence_transformers import SentenceTransformer

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))

m = SentenceTransformer("BAAI/bge-m3", device="cpu"); m.max_seq_length = 512
Q = m.encode([g["question"] for g in gen], batch_size=8, normalize_embeddings=True,
             convert_to_numpy=True, show_progress_bar=False)

def topk(sims, k=10):
    seen,out=set(),[]
    for i in np.argsort(-sims):
        c=codes[i]
        if c and c not in seen:
            seen.add(c); out.append(c)
            if len(out)>=k: break
    return out

fails, ranks = [], []
for i,g in enumerate(gen):
    top = topk(D@Q[i])
    r = top.index(g["doc_code"])+1 if g["doc_code"] in top else 0
    ranks.append(r)
    if r==0 or r>5:
        fails.append(dict(q=g["question"], gold=g["doc_code"], dept=g["dept"],
                          persona=g["persona"], rank=r, top3=top[:3]))
print(f"tổng {len(gen)} câu")
print(f"  rank 1      : {sum(1 for r in ranks if r==1)}")
print(f"  rank 2-3    : {sum(1 for r in ranks if 2<=r<=3)}")
print(f"  rank 4-5    : {sum(1 for r in ranks if 4<=r<=5)}")
print(f"  rank 6-10   : {sum(1 for r in ranks if 6<=r<=10)}")
print(f"  KHÔNG lọt top-10 : {sum(1 for r in ranks if r==0)}  <- nghi nhãn sai")
json.dump(fails, open("/tmp/gen_fails.json","w"), ensure_ascii=False, indent=1)
print(f"\n{len(fails)} câu cần soi (rank 0 hoặc >5) -> /tmp/gen_fails.json")
