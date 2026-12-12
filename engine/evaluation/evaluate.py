"""Bộ đánh giá PlantIQ RAG — sinh số liệu cho Chương 6 luận văn.

Đo:
  1) IR retrieval metrics + Ablation (dense / bm25 / hybrid / hybrid+rerank)
  2) Chất lượng câu trả lời: RAG vs Baseline (LLM không RAG) — độ phủ đáp án
  3) Chống ảo giác (strict mode): tỷ lệ từ chối đúng trên câu ngoài phạm vi
  4) Độ trễ (latency): P50 / P95 / trung bình

Chạy:  PYTHONPATH=. python evaluation/evaluate.py [--sleep 4]
Xuất:  evaluation/results/  (JSON + PNG + Markdown)
"""
from __future__ import annotations

import json
import math
import statistics
import time
from pathlib import Path

from config import settings
from indexing.embeddings import embed_query
from indexing.vectorstore import query as dense_query
from retrieval import hybrid
from retrieval.rerank import rerank
from serving import llm, rag

HERE = Path(__file__).parent
OUT = HERE / "results"
OUT.mkdir(exist_ok=True)


def _gen(prompt: str, retries: int = 5) -> str:
    """Gọi LLM có retry/backoff cho lỗi tạm thời (429/503) của free tier."""
    for i in range(retries):
        try:
            return llm.generate(prompt)
        except Exception as e:
            wait = 4 * (i + 1)
            print(f"   [retry {i+1}/{retries}] {str(e)[:60]} — chờ {wait}s")
            time.sleep(wait)
    return ""  # bỏ qua nếu vẫn lỗi


# ─────────────────────────── Retrieval theo từng cấu hình (ablation) ───────────────────────────
def _sources(hits: list[dict]) -> list[str]:
    """Danh sách source_path theo thứ tự, loại trùng (giữ thứ hạng đầu tiên)."""
    seen, out = set(), []
    for h in hits:
        sp = h.get("meta", {}).get("source_path", "")
        if sp and sp not in seen:
            seen.add(sp); out.append(sp)
    return out


def retrieve(cfg: str, q: str, k: int) -> list[str]:
    if cfg == "dense":
        hits = dense_query(embed_query(q), settings.top_k_dense)
    elif cfg == "bm25":
        hits = hybrid._bm25_search(q, settings.top_k_bm25)
    elif cfg == "hybrid":
        hits = hybrid.hybrid_search(q)
    elif cfg == "hybrid_rerank":
        hits = rerank(q, hybrid.hybrid_search(q))
    else:
        raise ValueError(cfg)
    return _sources(hits)[:k]


# ─────────────────────────── IR metrics (1 gold source / câu) ───────────────────────────
def ir_metrics(ranked: list[str], gold: str, k: int) -> dict:
    rank = next((i + 1 for i, s in enumerate(ranked[:k]) if s == gold), 0)
    hit = 1.0 if rank else 0.0
    return {
        "hit": hit,
        "mrr": 1.0 / rank if rank else 0.0,
        "ndcg": 1.0 / math.log2(rank + 1) if rank else 0.0,  # IDCG=1 (một gold)
        "recall": hit,
        "precision": (1.0 / k) if rank else 0.0,
    }


def run_ablation(golden: dict, k: int = 3) -> dict:
    configs = ["dense", "bm25", "hybrid", "hybrid_rerank"]
    table = {}
    for cfg in configs:
        agg = {"hit": [], "mrr": [], "ndcg": [], "recall": [], "precision": []}
        for item in golden["in_scope"]:
            ranked = retrieve(cfg, item["question"], k)
            m = ir_metrics(ranked, item["gold_source"], k)
            for key in agg:
                agg[key].append(m[key])
        table[cfg] = {key: round(statistics.mean(v), 4) for key, v in agg.items()}
    return table


# ─────────────────────────── Chất lượng câu trả lời: RAG vs Baseline ───────────────────────────
def _coverage(answer: str, keywords: list[str]) -> float:
    a = answer.lower()
    hit = sum(1 for kw in keywords if kw.lower() in a)
    return hit / len(keywords) if keywords else 0.0


def run_answer_quality(golden: dict, sleep: float) -> dict:
    rag.set_strict(False)
    rag_cov, base_cov, latencies, retr_lat = [], [], [], []
    samples = []
    for item in golden["in_scope"]:
        q, kws = item["question"], item.get("keywords", [])
        # RAG
        t0 = time.perf_counter()
        prompt, _ = rag.build_prompt(q)
        t1 = time.perf_counter()
        ans = _gen(prompt)
        t2 = time.perf_counter()
        rc = _coverage(ans, kws)
        # Baseline: LLM không RAG (chỉ câu hỏi)
        base = _gen(f"Trả lời ngắn gọn câu hỏi sau: {q}")
        bc = _coverage(base, kws)

        rag_cov.append(rc); base_cov.append(bc)
        retr_lat.append((t1 - t0) * 1000); latencies.append((t2 - t0) * 1000)
        samples.append({"q": q, "rag_cov": round(rc, 2), "base_cov": round(bc, 2), "answer": ans[:160]})
        time.sleep(sleep)

    def pstat(xs):
        xs = sorted(xs)
        return {"mean": round(statistics.mean(xs), 1),
                "p50": round(statistics.median(xs), 1),
                "p95": round(xs[max(0, math.ceil(0.95 * len(xs)) - 1)], 1)}

    return {
        "rag_coverage": round(statistics.mean(rag_cov), 4),
        "baseline_coverage": round(statistics.mean(base_cov), 4),
        "latency_total_ms": pstat(latencies),
        "latency_retrieval_ms": pstat(retr_lat),
        "samples": samples,
    }


# ─────────────────────────── Chống ảo giác (strict mode) ───────────────────────────
REFUSAL = "không tìm thấy thông tin trong tài liệu"


def run_anti_hallucination(golden: dict, sleep: float) -> dict:
    rag.set_strict(True)
    refused = 0
    detail = []
    for item in golden["out_of_scope"]:
        ans = ""
        for i in range(5):
            try: ans = rag.ask(item["question"]).text; break
            except Exception as e: print(f"   [retry {i+1}] {str(e)[:50]}"); time.sleep(4 * (i + 1))
        ok = REFUSAL in ans.lower()
        refused += ok
        detail.append({"q": item["question"], "refused": ok, "answer": ans[:80]})
        time.sleep(sleep)
    rag.set_strict(False)
    n = len(golden["out_of_scope"])
    return {"refusal_rate": round(refused / n, 4), "refused": refused, "total": n, "detail": detail}


# ─────────────────────────── Biểu đồ ───────────────────────────
def make_charts(ablation: dict, quality: dict):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as e:
        print(f"[!] Bỏ qua biểu đồ (matplotlib chưa có: {e})")
        return []

    charts = []
    # 1) Ablation: MRR & nDCG theo cấu hình
    cfgs = list(ablation.keys())
    labels = {"dense": "Dense", "bm25": "BM25", "hybrid": "Hybrid", "hybrid_rerank": "Hybrid+Rerank"}
    x = range(len(cfgs))
    fig, ax = plt.subplots(figsize=(7, 4.2))
    w = 0.38
    ax.bar([i - w/2 for i in x], [ablation[c]["mrr"] for c in cfgs], w, label="MRR", color="#2563EB")
    ax.bar([i + w/2 for i in x], [ablation[c]["ndcg"] for c in cfgs], w, label="nDCG@3", color="#10B981")
    ax.set_xticks(list(x)); ax.set_xticklabels([labels[c] for c in cfgs])
    ax.set_ylim(0, 1.05); ax.set_ylabel("Điểm"); ax.set_title("Ablation: hiệu quả truy hồi theo cấu hình")
    ax.legend(); ax.grid(axis="y", alpha=.3)
    p = OUT / "ablation.png"; fig.tight_layout(); fig.savefig(p, dpi=130); plt.close(fig); charts.append(str(p))

    # 2) RAG vs Baseline
    fig, ax = plt.subplots(figsize=(5.5, 4.2))
    vals = [quality["baseline_coverage"], quality["rag_coverage"]]
    ax.bar(["LLM không RAG", "PlantIQ RAG"], vals, color=["#94A3B8", "#2563EB"])
    for i, v in enumerate(vals):
        ax.text(i, v + 0.02, f"{v:.0%}", ha="center", fontweight="bold")
    ax.set_ylim(0, 1.1); ax.set_ylabel("Độ phủ đáp án"); ax.set_title("Chất lượng trả lời: RAG vs Baseline")
    ax.grid(axis="y", alpha=.3)
    p = OUT / "rag_vs_baseline.png"; fig.tight_layout(); fig.savefig(p, dpi=130); plt.close(fig); charts.append(str(p))
    return charts


# ─────────────────────────── Xuất Markdown cho Chương 6 ───────────────────────────
def to_markdown(res: dict) -> str:
    ab = res["ablation"]; q = res["quality"]; ah = res["anti_hallucination"]
    L = ["# Kết quả thực nghiệm PlantIQ RAG\n",
         f"*Corpus: {res['corpus_docs']} tài liệu · {res['in_scope']} câu hỏi in-scope · {res['out_scope']} câu out-of-scope · LLM: {res['llm']}*\n",
         "## Bảng 6.1 — Ablation truy hồi (top-k=3)\n",
         "| Cấu hình | Hit@3 | MRR | nDCG@3 | Recall@3 | Precision@3 |",
         "|----------|:----:|:---:|:------:|:--------:|:-----------:|"]
    names = {"dense": "Dense (BGE)", "bm25": "BM25", "hybrid": "Hybrid (RRF)", "hybrid_rerank": "Hybrid + Rerank"}
    for c in ["dense", "bm25", "hybrid", "hybrid_rerank"]:
        m = ab[c]
        L.append(f"| {names[c]} | {m['hit']:.2f} | {m['mrr']:.3f} | {m['ndcg']:.3f} | {m['recall']:.2f} | {m['precision']:.3f} |")
    L += ["\n## Bảng 6.2 — Chất lượng trả lời (độ phủ đáp án)\n",
          "| Phương pháp | Độ phủ đáp án |",
          "|-------------|:-------------:|",
          f"| LLM không RAG (baseline) | {q['baseline_coverage']:.1%} |",
          f"| **PlantIQ RAG** | **{q['rag_coverage']:.1%}** |",
          "\n## Bảng 6.3 — Độ trễ (ms)\n",
          "| Giai đoạn | Trung bình | P50 | P95 |",
          "|-----------|:----------:|:---:|:---:|",
          f"| Truy hồi | {q['latency_retrieval_ms']['mean']} | {q['latency_retrieval_ms']['p50']} | {q['latency_retrieval_ms']['p95']} |",
          f"| Tổng (truy hồi + sinh) | {q['latency_total_ms']['mean']} | {q['latency_total_ms']['p50']} | {q['latency_total_ms']['p95']} |",
          "\n## Bảng 6.4 — Chống ảo giác (strict mode)\n",
          f"- Câu ngoài phạm vi từ chối đúng: **{ah['refused']}/{ah['total']}** = **{ah['refusal_rate']:.1%}**\n",
          "![Ablation](ablation.png)\n\n![RAG vs Baseline](rag_vs_baseline.png)\n"]
    return "\n".join(L)


# ─────────────────────────── Main ───────────────────────────
def main(sleep: float):
    golden = json.loads((HERE / "golden.json").read_text(encoding="utf-8"))
    corpus = json.loads((HERE / "corpus.json").read_text(encoding="utf-8"))
    # Dựng BM25 trong tiến trình này (in-memory) từ chunk đã seed
    from indexing.vectorstore import get_collection
    col = get_collection().get(include=["documents", "metadatas"])
    hybrid.build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])
    print(f"→ BM25 dựng từ {len(col['ids'])} chunk")
    print("→ Ablation truy hồi…")
    ablation = run_ablation(golden, k=3)
    print("→ Chất lượng trả lời (RAG vs baseline)…")
    quality = run_answer_quality(golden, sleep)
    print("→ Chống ảo giác (strict)…")
    anti = run_anti_hallucination(golden, sleep)

    res = {
        "llm": f"{settings.llm_backend}:{settings.openai_model if settings.llm_backend=='openai' else settings.llm_model}",
        "corpus_docs": len(corpus), "in_scope": len(golden["in_scope"]), "out_scope": len(golden["out_of_scope"]),
        "ablation": ablation, "quality": quality, "anti_hallucination": anti,
    }
    (OUT / "eval_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    charts = make_charts(ablation, quality)
    md = to_markdown(res)
    (OUT / "chapter6_results.md").write_text(md, encoding="utf-8")
    print("\n" + md)
    print(f"\n✅ Đã lưu: {OUT}/eval_results.json · chapter6_results.md · {len(charts)} biểu đồ")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sleep", type=float, default=4.0, help="Nghỉ giữa các lần gọi LLM (tránh rate-limit free tier)")
    main(ap.parse_args().sleep)
