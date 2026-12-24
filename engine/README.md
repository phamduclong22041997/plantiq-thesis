# PlantIQ — Trợ lý tri thức nhà máy (on-premise, CPU-only)

Hệ thống RAG nội bộ giúp quản lý & khai thác tri thức sản xuất (SOP, tài liệu kỹ
thuật, bảo trì, tiêu chuẩn, đào tạo). Chạy hoàn toàn on-premise, không GPU, không
gửi dữ liệu ra ngoài.

> Luận văn Thạc sĩ AI — Phạm Đức Long (MSA29HCM). Xem kế hoạch: [PLAN.md](PLAN.md).

## Kiến trúc
```
Nguồn (Folder/SQL/MongoDB)
  → Indexing: crawl → filter → load → dedup → auto-tag → chunk → embed(BGE-M3) → ChromaDB + KB
  → Serving:  query
       ├─ cổng TỒN TẠI THỰC THỂ   → mã không có trong sổ đăng ký thì TỪ CHỐI ngay (0,0 s)
       ├─ tra sổ đăng ký ISO       → đếm / liệt kê / tra mã / phiên bản (< 0,5 s, không gọi LLM)
       └─ RAG: hybrid(dense+BM25) → RRF → rerank(bge-reranker-base, 10 ứng viên)
               → LLM(Qwen2.5-3B) → answer + citation
```

**Thứ tự ba nhánh là thứ tự an toàn, không tuỳ ý.** Cổng chặn phải chạy TRƯỚC
nhánh tra sổ: câu hỏi trộn một mã thật với một mã bịa sẽ khớp nhánh tra sổ ở mã
thật rồi trả lời luôn, và mã bịa lọt qua im lặng.

**Vì sao cổng chặn là phép TRA CỨU chứ không phải so độ tương đồng:** đo trên
index thật, câu hỏi bịa thực thể nhưng dùng đúng từ vựng nhà máy đạt điểm liên
quan **cao hơn** nhiều câu hỏi thật. Hai phân bố chồng lên nhau nên không ngưỡng
nào tách được. Chỉ đối chiếu sổ đăng ký mới phân biệt được mã có thật với mã bịa.

**Ba trạng thái, không phải hai:**

| Mã trong câu hỏi | Trả lời |
|---|---|
| không có trong sổ | từ chối, nói rõ loại (tài liệu / thiết bị / bồn chứa) |
| có trong sổ, đã nạp nội dung | trả lời kèm trích dẫn |
| có trong sổ, **chưa nạp nội dung** | nói đúng như vậy, **không** trả lời bằng tài liệu khác |

## Cấu trúc thư mục
| Thư mục | Vai trò |
|---------|---------|
| `ingestion/` | crawler, loader, dedup, tagging, chunking |
| `indexing/`  | embeddings (BGE-M3), vectorstore (ChromaDB) |
| `retrieval/` | hybrid (dense+BM25), rerank, **entity_gate** (cổng tồn tại thực thể) |
| `serving/`   | llm (Ollama), rag (orchestration), stats (tra sổ), redact (che danh tính), api (FastAPI) |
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
pytest -q                                  # unit tests (gồm tests/test_doc_code.py)
python evaluation/ragas_eval.py data/sample/testset.json   # RAGAS + Quality Gate
```

## Ràng buộc thiết kế
- **CPU-only**: Qwen2.5-3B (Q4) qua Ollama; rerank top-3 để giảm prefill; streaming.
- **RAG thuần**: không fine-tune LLM (bơm tri thức qua truy hồi).
- **Bảo mật**: mọi thứ nội bộ; nguồn dữ liệu chỉ đọc; không di chuyển file gốc.

### Ghi chú về reranker
Giai đoạn thí điểm đo `BGE-reranker-v2-m3` trên laptop 4 nhân: **21,8 s/câu** —
vượt xa ngân sách, nên kết luận là cần GPU. Khi triển khai lên server 16 vCPU,
đo lại bằng `bge-reranker-base` và quét số ứng viên: **3,2 s/câu** với 10 ứng
viên, Hit@1 **23,3% → 46,7%**. Kết luận cũ đúng với *mô hình đó, máy đó*, nhưng
sai nếu coi là kết luận chung — nên reranker **nằm trong đường chạy thật**.
10 ứng viên tốt hơn 20 ở cả độ chính xác lẫn thời gian.

## Biến môi trường đáng chú ý
| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `EMBED_BACKEND` | `bge` | `bge` (server) hoặc `light` (MiniLM, máy yếu) |
| `STRICT_MODE` | `False` | bật cổng theo ngưỡng tương đồng (đã đo là **không đủ**, xem trên) |
| `LLM_REPEAT_PENALTY` | `1.18` | mặc định 1.1 của Ollama quá yếu — mô hình lặp nguyên một dòng khi ngữ cảnh không liên quan |
| `REDACT_TERMS` | *(rỗng)* | che danh tính ở **đầu ra** khi quay clip/trình bên ngoài; rỗng = không đổi hành vi |
| `ADMIN_PASSWORD` | *(bắt buộc)* | không có mật khẩu mặc định; thiếu thì API không khởi động |
