# CODING PLAN — Enterprise RAG (thực thi & chạy thật)

> Mục tiêu: đưa scaffold → **hệ thống chạy được end-to-end**, demo trên data mẫu, rồi
> sẵn sàng chạy trên data thật phòng Sản xuất (SOP/ISO/GMP/bảo trì).
> Máy dev: Mac Intel (CPU-only). Deploy thật: VM Ubuntu trên server R740.

---

## GIAI ĐOẠN 0 — Môi trường (đang làm)
- [x] Tạo venv `.venv` (python3.12)
- [x] Cài deps nhẹ: `chromadb`, `rank-bm25`, `ollama`
- [ ] Cài `FlagEmbedding` (BGE-M3 embedding + reranker) — tải torch (~nặng)
- [ ] Cài Ollama (server) + `ollama pull qwen2.5:3b`
- [ ] (Tuỳ chọn) `fastapi`, `uvicorn`, `streamlit` cho API/UI

## GIAI ĐOẠN 1 — Smoke test core (không cần model nặng)  ✅ đã test trước đó
- [x] `crawler.py` — quét folder, thu metadata, lọc định dạng
- [x] `chunking.py` — chia đoạn 512/64
- [x] `dedup.py` — phát hiện trùng (hash)
- [ ] `loader.py` — trích xuất text (txt/pdf/docx/xlsx)

## GIAI ĐOẠN 2 — Indexing pipeline (cần BGE-M3)
- [ ] `embeddings.py` — load BGE-M3, embed thử 1 câu
- [ ] `vectorstore.py` — tạo ChromaDB collection, add/query thử
- [ ] `scripts/run_index.py --source data/sample --no-tag` — index file SOP mẫu
- [ ] Kiểm tra: `count()` > 0 (có chunk trong KB)

## GIAI ĐOẠN 3 — Retrieval (cần BGE-M3 + reranker)
- [ ] `hybrid.py` — dense + BM25 + RRF, truy vấn thử
- [ ] `rerank.py` — BGE-reranker, giữ top-3
- [ ] Test: hỏi "quy trình vệ sinh máy E-201" → trả về đúng đoạn SOP

## GIAI ĐOẠN 4 — Generation (cần Ollama + Qwen)
- [ ] `llm.py` — gọi Ollama, sinh thử
- [ ] `rag.py` — retrieve→rerank→prompt→answer (grounded + citation)
- [ ] Test end-to-end: câu hỏi → câu trả lời có trích dẫn [1]

## GIAI ĐOẠN 5 — API + UI
- [ ] `api.py` — chạy `uvicorn serving.api:app`, test `/ask`
- [ ] `ui/app.py` — chạy Streamlit, hỏi qua giao diện
- [ ] Milestone: **DEMO chạy được** (hỏi → trả lời + nguồn)

## GIAI ĐOẠN 6 — Data thật (khi công ty duyệt)
- [ ] Nạp tài liệu SOP/ISO/GMP/bảo trì thật vào `data/production/`
- [ ] Chạy indexing (có auto-tag)
- [ ] Xây bộ test ground-truth 50–100 câu

## GIAI ĐOẠN 7 — Thực nghiệm (điền Chương 6 report)
- [ ] Baseline: B0 no-RAG, B1 BM25, B2 dense, B3 hybrid, P hybrid+rerank
- [ ] Ablation: embedding (BGE-M3 vs E5), chunk (256/512/1024), top-k (3/5/10), 3B vs 7B
- [ ] Đo: Precision/Recall/MRR/nDCG, RAGAS, latency, user satisfaction
- [ ] Xuất bảng số → điền vào `report/Thesis_Report_EN.tex` (Chương 6)

---

## MỐC QUAN TRỌNG
1. **M1 — Demo mẫu chạy** (GĐ1–5, trên data SOP mẫu) ← đang hướng tới
2. **M2 — Chạy data thật** (GĐ6)
3. **M3 — Số liệu Chương 6** (GĐ7) → hoàn thiện luận văn

## LỆNH CHẠY NHANH (sau khi cài xong)
```bash
cd reference/code/enterprise-rag
source .venv/bin/activate
ollama serve &                 # chạy Ollama server
ollama pull qwen2.5:3b         # tải model (~2GB, 1 lần)
python scripts/run_index.py --source data/sample --no-tag
uvicorn serving.api:app --port 8000    # + streamlit run ui/app.py
```

## LƯU Ý
- Mac Intel CPU-only → embedding + LLM chậm; đủ để DEMO, không phải production.
- Deploy thật lên VM Ubuntu server R740 khi có data (giống hệt các lệnh trên).
