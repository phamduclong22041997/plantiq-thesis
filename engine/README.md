# PlantIQ — Trợ lý tri thức nhà máy (on-premise, CPU-only)

Hệ thống RAG nội bộ giúp quản lý & khai thác tri thức sản xuất (SOP, tài liệu kỹ
thuật, bảo trì, tiêu chuẩn, đào tạo). Chạy hoàn toàn on-premise, không GPU, không
gửi dữ liệu ra ngoài.

> Luận văn Thạc sĩ AI — Phạm Đức Long (MSA29HCM). Xem kế hoạch: [PLAN.md](PLAN.md).

## Kiến trúc
```
Nguồn (Folder/SQL/MongoDB)
  → Indexing: crawl → filter → load → dedup → auto-tag → chunk → embed(BGE-M3) → ChromaDB + KB
  → Serving:  query → hybrid(dense+BM25) → RRF → rerank(BGE-v2-m3) → LLM(Qwen2.5-3B) → answer + citation
```

## Cấu trúc thư mục
| Thư mục | Vai trò |
|---------|---------|
| `ingestion/` | crawler, loader, dedup, tagging, chunking |
| `indexing/`  | embeddings (BGE-M3), vectorstore (ChromaDB) |
| `retrieval/` | hybrid (dense+BM25), rerank |
| `serving/`   | llm (Ollama), rag (orchestration), api (FastAPI) |
| `ui/`        | Streamlit |
| `evaluation/`| RAGAS + Quality Gate |
| `ops/`       | Docker, CI/CD, monitoring |
| `tests/`     | PyTest |
| `scripts/`   | run_index.py (pipeline indexing) |

## Cài đặt & chạy
```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Dịch vụ nền
docker compose up -d ollama chromadb
ollama pull qwen2.5:3b-instruct

# Index dữ liệu mẫu → chạy API + UI
python scripts/run_index.py --source data/sample
uvicorn serving.api:app --port 8000
streamlit run ui/app.py
```

## Kiểm thử & đánh giá
```bash
pytest -q                                  # unit tests
python evaluation/ragas_eval.py data/sample/testset.json   # RAGAS + Quality Gate
```

## Ràng buộc thiết kế
- **CPU-only**: Qwen2.5-3B (Q4) qua Ollama; rerank top-3 để giảm prefill; streaming.
- **RAG thuần**: không fine-tune LLM (bơm tri thức qua truy hồi).
- **Bảo mật**: mọi thứ nội bộ; nguồn dữ liệu chỉ đọc; không di chuyển file gốc.
