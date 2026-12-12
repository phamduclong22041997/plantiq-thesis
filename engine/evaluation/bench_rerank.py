"""Đo lại thời gian rerank thật (sạch, không bị nhiễu bởi máy ngủ)."""
import time, json
from indexing.vectorstore import get_collection
from retrieval import hybrid
from evaluation.rq2_rerank import golden, _bm25, CAND

_bm25()
gold = golden()[:8]
from sentence_transformers import CrossEncoder
ce = CrossEncoder("BAAI/bge-reranker-v2-m3", device="cpu", max_length=512)
# warm-up để loại chi phí khởi tạo lần đầu
ce.predict([("warm up", "warm up passage")])

pairs_total, t_total = 0, 0.0
for q, _ in gold:
    cand = hybrid.hybrid_search(q)[:CAND]
    if not cand: continue
    p = [(q, (c.get("text") or "")[:2000]) for c in cand]
    t0 = time.perf_counter(); ce.predict(p); dt = time.perf_counter() - t0
    pairs_total += len(p); t_total += dt
    print(f"  {len(p)} cặp trong {dt:.1f}s ({dt/len(p):.2f}s/cặp)", flush=True)

print(f"\nTỔNG: {pairs_total} cặp / {t_total:.1f}s", flush=True)
print(f"  {t_total/pairs_total:.2f} s/cặp | {t_total/len(gold):.1f} s/truy vấn (top-{CAND})", flush=True)
json.dump(dict(pairs=pairs_total, sec=t_total, sec_per_pair=t_total/pairs_total,
               sec_per_query=t_total/len(gold), cand=CAND, n_bench=len(gold)),
          open("/tmp/rq2_timing.json","w"), indent=2)
