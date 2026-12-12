# Kết quả thực nghiệm PlantIQ RAG

*Corpus: 9 tài liệu · 18 câu hỏi in-scope · 8 câu out-of-scope · LLM: ollama:qwen2.5:1.5b-instruct*

## Bảng 6.1 — Ablation truy hồi (top-k=3)

| Cấu hình | Hit@3 | MRR | nDCG@3 | Recall@3 | Precision@3 |
|----------|:----:|:---:|:------:|:--------:|:-----------:|
| Dense (BGE) | 1.00 | 0.944 | 0.959 | 1.00 | 0.333 |
| BM25 | 1.00 | 1.000 | 1.000 | 1.00 | 0.333 |
| Hybrid (RRF) | 1.00 | 0.944 | 0.959 | 1.00 | 0.333 |
| Hybrid + Rerank | 1.00 | 0.944 | 0.959 | 1.00 | 0.333 |

## Bảng 6.2 — Chất lượng trả lời (độ phủ đáp án)

| Phương pháp | Độ phủ đáp án |
|-------------|:-------------:|
| LLM không RAG (baseline) | 10.2% |
| **PlantIQ RAG** | **91.7%** |

## Bảng 6.3 — Độ trễ (ms)

| Giai đoạn | Trung bình | P50 | P95 |
|-----------|:----------:|:---:|:---:|
| Truy hồi | 97.1 | 75.4 | 325.0 |
| Tổng (truy hồi + sinh) | 12645.8 | 10644.5 | 27145.7 |

## Bảng 6.4 — Chống ảo giác (strict mode)

- Câu ngoài phạm vi từ chối đúng: **7/8** = **87.5%**

![Ablation](ablation.png)

![RAG vs Baseline](rag_vs_baseline.png)
