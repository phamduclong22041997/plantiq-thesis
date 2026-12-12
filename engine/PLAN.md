# PLAN — Kế hoạch triển khai code (Enterprise RAG)

Hệ thống RAG on-premise, CPU-only, cho quản lý tri thức nhà máy.
Tham chiếu proposal: `../Proposal_RAG_[Company].pdf`.

## Nguyên tắc
- **RAG thuần** (không fine-tune LLM). Tri thức bơm qua truy hồi.
- **CPU-first**: Qwen2.5-3B (GGUF Q4) qua Ollama; giới hạn ngữ cảnh top-3.
- **On-premise**: mọi dịch vụ chạy nội bộ (Docker Compose), không gọi API ngoài.
- **Không di chuyển file gốc**: chỉ lưu tham chiếu Source Path.

## Kiến trúc module (khớp cấu trúc repo)
```
ingestion/  → crawl + filter + load + dedup + tag + chunk
indexing/   → embedding (BGE-M3) + ChromaDB + knowledge base
retrieval/  → hybrid (dense+BM25) + RRF + reranker
serving/    → orchestration + LLM (Ollama) + FastAPI
ui/         → Streamlit
evaluation/ → RAGAS + benchmark
```

## Lộ trình code (map với kế hoạch 14 tuần)

### Giai đoạn 1 — Nền tảng (Tuần 1–2)  ✅ scaffold sẵn
- [x] Cấu trúc repo, `config.py`, `requirements.txt`, `.env`
- [x] Docker Compose (Ollama + ChromaDB + App + UI + monitoring)
- [ ] Chạy thử Ollama + tải model Qwen2.5-3B

### Giai đoạn 2 — Dữ liệu (Tuần 3–4)
- [ ] `ingestion/crawler.py`: quét folder, thu metadata, lọc định dạng
- [ ] Kết nối SQL Server (`pyodbc`) + MongoDB (`pymongo`) → row/doc-to-text
- [ ] Chọn 1–2 phòng ban làm tập mẫu (`data/sample/`)

### Giai đoạn 3 — Indexing (Tuần 5–6)
- [ ] `ingestion/loader.py`: trích xuất nội dung (Unstructured)
- [ ] `ingestion/dedup.py`: hash + cosine similarity phát hiện trùng/phiên bản
- [ ] `ingestion/tagging.py`: LLM tự sinh tag
- [ ] `ingestion/chunking.py`: recursive 512/64
- [ ] `indexing/embeddings.py` (BGE-M3), `indexing/vectorstore.py` (ChromaDB)
- [ ] `scripts/run_index.py`: chạy pipeline indexing end-to-end

### Giai đoạn 4 — Serving (Tuần 7–8)
- [ ] `retrieval/hybrid.py`: dense + BM25 + RRF
- [ ] `retrieval/rerank.py`: BGE-reranker-v2-m3
- [ ] `serving/llm.py` (Ollama), `serving/rag.py` (orchestration + prompt + citation)
- [ ] `serving/api.py`: FastAPI `/ask`, streaming

### Giai đoạn 5 — Vận hành (Tuần 9–10)
- [ ] `ui/app.py`: Streamlit, hiển thị câu trả lời + nguồn
- [ ] CI/CD (GitHub Actions), Docker hoá, giám sát Prometheus/Grafana
- [ ] Quality Gate (RAGAS) trong pipeline

### Giai đoạn 6 — Đánh giá (Tuần 11–12)
- [ ] `evaluation/ragas_eval.py`: Faithfulness, Answer Relevancy, Context P/R
- [ ] Benchmark SLA trên CPU (latency prefill/generation, token/s)
- [ ] Tinh chỉnh chunk/retrieval/prompt

### Giai đoạn 7 — Báo cáo (Tuần 13–14)
- [ ] Hoàn thiện tài liệu, viết luận văn, slide/video

## Cách chạy nhanh (sau khi cài)
```bash
# 1. Cài phụ thuộc
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Khởi động dịch vụ nền (Ollama, ChromaDB)
docker compose up -d
ollama pull qwen2.5:3b-instruct

# 3. Index tập dữ liệu mẫu
python scripts/run_index.py --source data/sample

# 4. Chạy API + UI
uvicorn serving.api:app --reload
streamlit run ui/app.py
```

## Trạng thái hiện tại
Scaffold + starter code cho toàn bộ module đã tạo (có TODO). Các hàm cốt lõi
(chunking, embeddings, vectorstore, hybrid, rag) đã viết sẵn khung chạy được để
điền dữ liệu thật theo từng giai đoạn.
