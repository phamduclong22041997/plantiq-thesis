"""Đánh giá RAG bằng RAGAS: Faithfulness, Answer Relevancy, Context Precision/Recall.

Bộ test: data/sample/testset.json = [{"question","ground_truth"}].
Dùng làm Quality Gate trong CI/CD (chặn nếu dưới ngưỡng).
"""
from __future__ import annotations

import json
from pathlib import Path

from serving.rag import build_prompt
from serving import llm

THRESHOLDS = {"faithfulness": 0.85, "context_recall": 0.80}


def run_eval(testset_path: str) -> dict:
    items = json.loads(Path(testset_path).read_text(encoding="utf-8"))
    rows = []
    for it in items:
        prompt, sources = build_prompt(it["question"])
        answer = llm.generate(prompt)
        rows.append({
            "question": it["question"],
            "answer": answer,
            "ground_truth": it.get("ground_truth", ""),
            "contexts": [s.get("source_path", "") for s in sources],
        })

    try:
        from datasets import Dataset
        from ragas import evaluate
        from ragas.metrics import (answer_relevancy, context_precision,
                                    context_recall, faithfulness)
        ds = Dataset.from_list(rows)
        result = evaluate(ds, metrics=[faithfulness, answer_relevancy,
                                       context_precision, context_recall])
        scores = {k: float(v) for k, v in result.items()}
    except Exception as e:
        print(f"[!] RAGAS chưa chạy được ({e}); trả điểm rỗng.")
        scores = {}
    return scores


def quality_gate(scores: dict) -> bool:
    """True nếu đạt tất cả ngưỡng (dùng chặn phát hành trong CI/CD)."""
    return all(scores.get(k, 0) >= v for k, v in THRESHOLDS.items())


if __name__ == "__main__":
    import sys
    sc = run_eval(sys.argv[1] if len(sys.argv) > 1 else "data/sample/testset.json")
    print("Scores:", sc)
    print("Quality Gate:", "PASS" if quality_gate(sc) else "FAIL")
